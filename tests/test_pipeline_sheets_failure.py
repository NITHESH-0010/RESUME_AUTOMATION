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
