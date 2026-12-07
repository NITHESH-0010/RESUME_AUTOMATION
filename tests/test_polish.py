import asyncio
import json
from types import SimpleNamespace

from app import gemini_client
from app.polish import PolishedContent, polish_content


def test_polish_parses_json_and_sends_only_pruned_content(monkeypatch):
    captured = {}
    payload = {
        "career_objective": "",
        "education": [],
        "skills": ["Python"],
        "projects": [],
        "internships": [],
        "certifications": [],
        "achievements": [],
        "languages": [],
    }

    async def generate_json_text(prompt):
        captured["prompt"] = prompt
        return "```json\n" + json.dumps(payload) + "\n```"

    monkeypatch.setattr(gemini_client, "generate_json_text", generate_json_text)

    result = asyncio.run(
        polish_content(
            {
                "full_name": "NITHESH p",
                "email": "nithesh@example.com",
                "phone": "555-123-4567",
                "linkedin": "linkedin.com/in/nithesh",
                "github": "github.com/nithesh",
                "portfolio": "nithesh.example",
                "career_objective": "software role",
                "skills": "python",
                "education": "n/a",
            }
        )
    )

    assert isinstance(result, PolishedContent)
    assert result.skills == ["Python"]
    prompt = captured["prompt"]
    assert '"career_objective": "software role"' in prompt
    assert '"skills": "python"' in prompt
    assert "Keep every fact the user typed" in prompt
    assert "NEVER restate the name/title as a sentence" in prompt
    assert "NEVER add purpose or outcome clauses" in prompt
    for private_value in (
        "NITHESH p",
        "nithesh@example.com",
        "555-123-4567",
        "linkedin.com/in/nithesh",
        "github.com/nithesh",
        "nithesh.example",
    ):
        assert private_value not in prompt


def test_json_generation_requests_json_mime_type(monkeypatch):
    captured = {}

    class FakeResponse:
        status_code = 200

        def json(self):
            return {"candidates": [{"content": {"parts": [{"text": "{}"}]}}]}

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, *, json, headers):
            captured["payload"] = json
            return FakeResponse()

    monkeypatch.setattr(gemini_client, "settings", SimpleNamespace(
        gemini_api_key="test-key",
        gemini_model="test-model",
    ))
    monkeypatch.setattr(
        gemini_client.httpx,
        "AsyncClient",
        lambda timeout: FakeClient(),
    )

    asyncio.run(
        gemini_client._call_gemini(
            "prompt",
            model="test-model",
            response_mime_type="application/json",
        )
    )

    assert captured["payload"]["generationConfig"] == {
        "temperature": 0.2,
        "responseMimeType": "application/json",
    }
