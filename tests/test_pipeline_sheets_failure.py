import asyncio

from app import pipeline


def test_sheets_failures_do_not_stop_pdf_generation(monkeypatch):
    async def fail(*args, **kwargs):
        raise RuntimeError("sheets unavailable")

    async def generate_html(data):
        return "<html>candidate resume</html>"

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
    monkeypatch.setattr(pipeline, "generate_resume_html", generate_html)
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


def test_blank_pdf_is_not_emailed_and_admin_is_notified(monkeypatch, caplog):
    emails = []
    alerts = []

    async def succeed(*args, **kwargs):
        return None

    async def send_email(*args, **kwargs):
        emails.append(args)

    async def notify(data, message=None):
        alerts.append(message)

    monkeypatch.setattr(pipeline, "append_submission", succeed)
    monkeypatch.setattr(pipeline, "append_event", succeed)
    monkeypatch.setattr(pipeline, "update_submission", succeed)
    monkeypatch.setattr(
        pipeline, "generate_resume_html", lambda data: _async_value("<html></html>")
    )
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
