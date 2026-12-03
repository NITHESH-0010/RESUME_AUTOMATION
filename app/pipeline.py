"""
Runs the resume pipeline after the webhook has responded to the caller.
"""
import asyncio
import logging

from app.config import settings
from app.email_client import send_resume_email
from app.gemini_client import generate_resume_html
from app.pdf_client import html_to_pdf
from app.sheets_client import append_event, append_submission, update_submission
from app.telegram_client import notify_admin

logger = logging.getLogger("resume_automation.pipeline")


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
        html = await generate_resume_html(data)
    except Exception:
        logger.exception("Gemini generation failed for %s.", submission_id)
        await _fail_step(
            row_number, submission_id, "gemini", "Resume generation failed"
        )
        return
    await _record_event(submission_id, "gemini", "ok", "Resume HTML generated")

    try:
        pdf_bytes = await html_to_pdf(html)
    except Exception:
        logger.exception("PDF conversion failed for %s.", submission_id)
        await _fail_step(row_number, submission_id, "pdf", "PDF generation failed")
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
