import asyncio
from types import SimpleNamespace

from app import gemini_client


def _response(html):
    return {"candidates": [{"content": {"parts": [{"text": html}]}}]}


def test_empty_body_retries_with_next_configured_model(monkeypatch, caplog):
    calls = []
    responses = [
        _response("<html><head><style>body { color: red; }</style></head><body></body></html>"),
        _response(
            "<html><body>"
            + ("Candidate resume content contains user-provided information. " * 2)
            + "</body></html>"
        ),
    ]

    async def call_gemini(prompt, model=None):
        calls.append(model)
        return responses.pop(0)

    monkeypatch.setattr(
        gemini_client,
        "settings",
        SimpleNamespace(gemini_model="model-one, model-two"),
    )
    monkeypatch.setattr(gemini_client, "_call_gemini", call_gemini)

    result = asyncio.run(
        gemini_client.generate_resume_html(
            {
                "submission_id": "id-1",
                "full_name": "Ada Candidate",
                "email": "ada@example.com",
                "skills": "Python",
            }
        )
    )

    assert calls == ["model-one", "model-two"]
    assert "Candidate resume content" in result
    assert "blank output" in caplog.text
