"""
Runs the resume pipeline after the webhook has responded to the caller.
"""
import asyncio
import json
import logging
from io import BytesIO

from pypdf import PdfReader

from app.config import settings
from app.email_client import send_resume_email
from app.pdf_client import html_to_pdf
from app.renderer import render_resume_html
from app.resume_service import build_resume
from app.sheets_client import append_event, append_submission, update_submission
from app.telegram_client import notify_admin

logger = logging.getLogger("resume_automation.pipeline")


def _extract_pdf_text(pdf_bytes: bytes) -> str:
    reader = PdfReader(BytesIO(pdf_bytes))
    return "\n".join(page.extract_text() or "" for page in reader.pages).strip()


async def _record_event(
    submission_id: str, step: str, result: str, detail: str
) -> None:
    try:
        await append_event(submission_id, step, result, detail)
    except Exception:
        logger.exception(
            "Could not log the %s step for %s to Google Sheets.",
            step,
            submission_id,
        )


async def _update_status(
    row_number: int | None, *, status: str, failed_step: str = ""
) -> None:
    try:
        await update_submission(
            row_number,
            status=status,
            failed_step=failed_step,
            model_used=settings.gemini_model,
        )
    except Exception:
        logger.exception(
            "Could not update submission status in Google Sheets."
        )


async def _fail_step(
    row_number: int | None, submission_id: str, step: str, detail: str
) -> None:
    await _record_event(submission_id, step, "failed", detail)
    await _update_status(row_number, status="failed", failed_step=step)


async def _notify_pdf_failure(data: dict, message: str) -> None:
    try:
        await notify_admin(data, message=message)
    except Exception:
        logger.exception(
            "Could not send PDF failure alert for %s.",
            data["submission_id"],
        )


async def process_submission(data: dict) -> None:
    submission_id = data["submission_id"]

    try:
        row_number = await append_submission(data)
    except Exception:
        logger.exception(
            "Could not append submission %s to Google Sheets; continuing pipeline.",
            submission_id,
        )
        row_number = None

    await _record_event(submission_id, "received", "ok", "Submission accepted")
    await _update_status(row_number, status="processing")

    try:
        resume, info = await build_resume(
            data,
            mode=data.get("mode", "polish"),
        )
        logger.info("Resume build result for %s: %s", submission_id, info)
        await _record_event(
            submission_id,
            "polish",
            "fallback" if info.get("fallback") else "ok",
            json.dumps(info, ensure_ascii=False),
        )
        html = render_resume_html(resume)
    except Exception:
        logger.exception("Resume construction failed for %s.", submission_id)
        await _fail_step(
            row_number, submission_id, "resume", "Resume construction failed"
        )
        return

    try:
        pdf_bytes = await html_to_pdf(html)
        pdf_text = await asyncio.to_thread(_extract_pdf_text, pdf_bytes)
    except Exception:
        logger.exception(
            "PDF rendering or text extraction failed for %s.", submission_id
        )
        await _fail_step(
            row_number, submission_id, "pdf", "PDF rendering or validation failed"
        )
        await _notify_pdf_failure(
            data, "The generated PDF could not be validated and was not emailed."
        )
        return

    visible_text_length = len("".join(pdf_text.split()))
    if visible_text_length < 50:
        logger.warning(
            "Generated PDF for %s contains only %d visible text characters; "
            "it will not be emailed.",
            submission_id,
            visible_text_length,
        )
        await _fail_step(
            row_number,
            submission_id,
            "pdf",
            "PDF contains fewer than 50 text characters",
        )
        await _notify_pdf_failure(
            data,
            "The generated PDF contained fewer than 50 text characters and was not emailed.",
        )
        return
    await _record_event(submission_id, "pdf", "ok", "PDF generated")

    results = await asyncio.gather(
        send_resume_email(data["email"], data["full_name"], pdf_bytes),
        notify_admin(data),
        return_exceptions=True,
    )
    email_result, telegram_result = results
    await _record_event(
        submission_id,
        "email",
        "failed" if isinstance(email_result, Exception) else "ok",
        "Resume email failed"
        if isinstance(email_result, Exception)
        else "Resume email sent",
    )
    await _record_event(
        submission_id,
        "telegram",
        "failed" if isinstance(telegram_result, Exception) else "ok",
        "Admin notification failed"
        if isinstance(telegram_result, Exception)
        else "Admin notification sent",
    )

    failed_step = ""
    if isinstance(email_result, Exception):
        logger.error("Email step failed for %s: %s", submission_id, email_result)
        failed_step = "email"
    if isinstance(telegram_result, Exception):
        logger.error("Telegram step failed for %s: %s", submission_id, telegram_result)
        if not failed_step:
            failed_step = "telegram"

    if failed_step:
        await _update_status(row_number, status="failed", failed_step=failed_step)
        return

    await _update_status(row_number, status="emailed")
    logger.info("Submission %s completed.", submission_id)
