import asyncio

from app import pipeline, resume_service
from app.models import Contact, ResumeData


def test_sheets_failures_do_not_stop_pdf_generation(monkeypatch):
    async def fail(*args, **kwargs):
        raise RuntimeError("sheets unavailable")

    async def build_resume(data, mode="polish"):
        return (
            ResumeData(
                contact=Contact(
                    full_name=data["full_name"],
                    email=data["email"],
                )
            ),
            {"mode": mode, "fallback": False},
        )

    async def generate_pdf(html):
        return b"pdf"

    async def succeed(*args, **kwargs):
        return None

    pdf_calls = []

    async def record_pdf(html):
        pdf_calls.append(html)
        return await generate_pdf(html)

    monkeypatch.setattr(pipeline, "append_submission", fail)
    monkeypatch.setattr(pipeline, "append_event", fail)
    monkeypatch.setattr(pipeline, "update_submission", fail)
    monkeypatch.setattr(pipeline, "build_resume", build_resume)
    monkeypatch.setattr(
        pipeline, "render_resume_html", lambda _: "<html>candidate resume</html>"
    )
    monkeypatch.setattr(pipeline, "html_to_pdf", record_pdf)
    monkeypatch.setattr(pipeline, "_extract_pdf_text", lambda _: "x" * 50)
    monkeypatch.setattr(pipeline, "send_resume_email", succeed)
    monkeypatch.setattr(pipeline, "notify_admin", succeed)

    asyncio.run(
        pipeline.process_submission(
            {
                "submission_id": "id-1",
                "full_name": "Ada Candidate",
                "email": "ada@example.com",
            }
        )
    )

    assert pdf_calls == ["<html>candidate resume</html>"]


def test_pipeline_renders_format_fallback_after_gemini_exception(monkeypatch, caplog):
    caplog.set_level("INFO", logger="resume_automation.pipeline")
    events = []
    pdf_html = []

    async def fail_polish(form):
        raise RuntimeError("Gemini unavailable")

    async def append_submission(data):
        return 2

    async def append_event(submission_id, step, result, detail):
        events.append((step, result, detail))

    async def update_submission(*args, **kwargs):
        return None

    async def render_pdf(html):
        pdf_html.append(html)
        return b"pdf"

    async def succeed(*args, **kwargs):
        return None

    monkeypatch.setattr(resume_service, "polish_content", fail_polish)
    monkeypatch.setattr(pipeline, "append_submission", append_submission)
    monkeypatch.setattr(pipeline, "append_event", append_event)
    monkeypatch.setattr(pipeline, "update_submission", update_submission)
    monkeypatch.setattr(pipeline, "html_to_pdf", render_pdf)
    monkeypatch.setattr(pipeline, "_extract_pdf_text", lambda _: "x" * 50)
    monkeypatch.setattr(pipeline, "send_resume_email", succeed)
    monkeypatch.setattr(pipeline, "notify_admin", succeed)

    asyncio.run(
        pipeline.process_submission(
            {
                "submission_id": "id-format-fallback",
                "mode": "polish",
                "full_name": "NITHESH p",
                "email": "nithesh@example.com",
                "skills": "python",
            }
        )
    )

    assert len(pdf_html) == 1
    assert "<h1>Nithesh P</h1>" in pdf_html[0]
    assert "Python" in pdf_html[0]
    polish_event = next(event for event in events if event[0] == "polish")
    assert polish_event[1] == "fallback"
    assert '"reason": "Gemini unavailable"' in polish_event[2]
    assert "Resume build result" in caplog.text


def test_blank_pdf_is_not_emailed_and_admin_is_notified(monkeypatch, caplog):
    emails = []
    alerts = []

    async def succeed(*args, **kwargs):
        return None

    async def send_email(*args, **kwargs):
        emails.append(args)

    async def notify(data, message=None):
        alerts.append(message)

    async def build_resume(data, mode="polish"):
        return (
            ResumeData(
                contact=Contact(
                    full_name=data["full_name"],
                    email=data["email"],
                )
            ),
            {"mode": mode, "fallback": False},
        )

    monkeypatch.setattr(pipeline, "append_submission", succeed)
    monkeypatch.setattr(pipeline, "append_event", succeed)
    monkeypatch.setattr(pipeline, "update_submission", succeed)
    monkeypatch.setattr(
        pipeline, "build_resume", build_resume
    )
    monkeypatch.setattr(pipeline, "render_resume_html", lambda _: "<html></html>")
    monkeypatch.setattr(
        pipeline, "html_to_pdf", lambda html: _async_value(b"blank pdf")
    )
    monkeypatch.setattr(pipeline, "_extract_pdf_text", lambda _: "short text")
    monkeypatch.setattr(pipeline, "send_resume_email", send_email)
    monkeypatch.setattr(pipeline, "notify_admin", notify)

    asyncio.run(
        pipeline.process_submission(
            {
                "submission_id": "id-blank",
                "full_name": "Ada Candidate",
                "email": "ada@example.com",
            }
        )
    )

    assert emails == []
    assert len(alerts) == 1
    assert "fewer than 50 text characters" in alerts[0]
    assert "will not be emailed" in caplog.text


async def _async_value(value):
    return value
