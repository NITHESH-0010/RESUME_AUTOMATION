import asyncio
import json
from unittest.mock import MagicMock

import pytest

from app import sheets_client


def _mock_service(headers):
    service = MagicMock()
    get_execute = service.spreadsheets.return_value.values.return_value.get.return_value.execute
    get_execute.return_value = {"values": [headers]}
    append_execute = service.spreadsheets.return_value.values.return_value.append.return_value.execute
    append_execute.return_value = {
        "updates": {"updatedRange": "'Submissions'!A2:M2"}
    }
    return service


def test_submission_append_maps_values_by_reordered_headers():
    headers = list(reversed(sheets_client.SUBMISSIONS_HEADERS))
    service = _mock_service(headers)
    data = {
        "submission_id": "id-1",
        "submitted_at": "2026-12-03T00:00:00+00:00",
        "mode": "standard",
        "full_name": "Ada Candidate",
        "email": "ada@example.com",
        "phone": "12345",
        "linkedin": "https://linkedin.com/in/ada",
        "github": "https://github.com/ada",
        "portfolio": "https://example.com",
        "career_objective": "User-provided objective",
        "uploaded_file": "must not be stored",
    }

    row_number = sheets_client._append_submission_sync(service, data)

    assert row_number == 2
    written = (
        service.spreadsheets.return_value.values.return_value.append.call_args.kwargs[
            "body"
        ]["values"][0]
    )
    row_by_header = dict(zip(headers, written))
    assert row_by_header["submission_id"] == "id-1"
    assert row_by_header["mode"] == "standard"
    assert json.loads(row_by_header["form_json"]) == {
        "mode": "standard",
        "full_name": "Ada Candidate",
        "email": "ada@example.com",
        "phone": "12345",
        "linkedin": "https://linkedin.com/in/ada",
        "github": "https://github.com/ada",
        "portfolio": "https://example.com",
        "career_objective": "User-provided objective",
    }
    assert "must not be stored" not in row_by_header["form_json"]


def test_status_updates_use_reordered_header_columns():
    headers = list(reversed(sheets_client.SUBMISSIONS_HEADERS))
    service = _mock_service(headers)

    sheets_client._update_submission_sync(
        service,
        8,
        status="processing",
        failed_step="",
        model_used="gemini-test",
    )

    updates = (
        service.spreadsheets.return_value.values.return_value.batchUpdate.call_args.kwargs[
            "body"
        ]["data"]
    )
    assert [update["range"] for update in updates] == [
        "'Submissions'!J8",
        "'Submissions'!I8",
        "'Submissions'!H8",
    ]


def test_deep_health_reports_missing_headers(monkeypatch, caplog):
    service = MagicMock()
    execute = service.spreadsheets.return_value.values.return_value.get.return_value.execute
    execute.side_effect = [
        {"values": [sheets_client.SUBMISSIONS_HEADERS[:-1]]},
        {"values": [sheets_client.EVENTS_HEADERS]},
    ]
    monkeypatch.setattr(sheets_client, "build_sheets_service", lambda: service)

    result = asyncio.run(sheets_client.check_sheet_health())

    assert result["status"] == "error"
    assert result["sheets"]["Submissions"]["missing_headers"] == ["form_json"]
    assert result["sheets"]["Events"]["status"] == "ok"
    assert "missing expected header(s): form_json" in caplog.text


def test_missing_header_raises_a_clear_error():
    service = _mock_service(sheets_client.SUBMISSIONS_HEADERS[:-1])

    with pytest.raises(sheets_client.MissingHeadersError, match="form_json"):
        sheets_client._append_submission_sync(
            service, {"submission_id": "id-1"}
        )
