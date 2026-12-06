import asyncio
import json
from unittest.mock import MagicMock

import pytest

from app import sheet_schema, sheets_client
from app.validators import validate_and_normalize
from scripts import init_sheet


def _mock_service(headers, *, updated_range="'Submissions'!A2:U2"):
    service = MagicMock()
    get_execute = service.spreadsheets.return_value.values.return_value.get.return_value.execute
    get_execute.return_value = {"values": [headers]} if headers is not None else {}
    append_execute = service.spreadsheets.return_value.values.return_value.append.return_value.execute
    append_execute.return_value = {
        "updates": {"updatedRange": updated_range}
    }
    return service


def test_header_lists_cover_all_validated_form_keys_and_mode():
    validated = validate_and_normalize(
        {"full_name": "Ada Candidate", "email": "ada@example.com"}
    )
    for key in validated:
        assert key in sheet_schema.SUBMISSIONS_HEADERS
    assert "mode" in sheet_schema.SUBMISSIONS_HEADERS
    assert sheets_client.SUBMISSIONS_HEADERS is sheet_schema.SUBMISSIONS_HEADERS
    assert sheets_client.EVENTS_HEADERS is sheet_schema.EVENTS_HEADERS
    assert init_sheet.SHEET_HEADERS is sheet_schema.SHEET_HEADERS


def test_submission_append_stores_all_14_inputs_verbatim_and_maps_reordered_headers():
    headers = list(reversed(sheets_client.SUBMISSIONS_HEADERS))
    service = _mock_service(headers)
    data = {
        "submission_id": "id-1",
        "submitted_at": "2026-12-03T00:00:00+00:00",
        "mode": "polish",
        "full_name": "Ada Candidate",
        "email": "ada@example.com",
        "phone": "+91 9876543210",
        "linkedin": "https://linkedin.com/in/ada",
        "github": "https://github.com/ada",
        "portfolio": "https://example.com",
        "career_objective": "-",
        "education": "B.Tech CS",
        "skills": "=Python, SQL",
        "projects": "Resume Builder",
        "certifications": "N/A",
        "internships": "Acme Corp",
        "achievements": "Hackathon Winner",
        "languages": "English",
        "uploaded_file": "must not be stored",
    }

    row_number = sheets_client._append_submission_sync(service, data)

    assert row_number == 2
    append_kwargs = (
        service.spreadsheets.return_value.values.return_value.append.call_args.kwargs
    )
    assert append_kwargs["valueInputOption"] == "RAW"
    written = append_kwargs["body"]["values"][0]
    row_by_header = dict(zip(headers, written))

    assert row_by_header["submission_id"] == "id-1"
    assert row_by_header["mode"] == "polish"
    assert row_by_header["status"] == "received"
    for field in sheet_schema.FORM_FIELDS:
        assert row_by_header[field] == data[field]
    assert row_by_header["career_objective"] == "-"
    assert row_by_header["certifications"] == "N/A"
    assert row_by_header["skills"] == "=Python, SQL"
    assert json.loads(row_by_header["form_json"]) == {
        field: data[field] for field in sheet_schema.RESUME_DATA_FIELDS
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

    body = (
        service.spreadsheets.return_value.values.return_value.batchUpdate.call_args.kwargs[
            "body"
        ]
    )
    assert body["valueInputOption"] == "RAW"
    updates = body["data"]
    expected = [
        f"'Submissions'!{sheets_client._column_name(headers.index(field) + 1)}8"
        for field in ("status", "failed_step", "model_used")
    ]
    assert [update["range"] for update in updates] == expected


def test_empty_row_1_writes_full_headers_before_append():
    service = _mock_service([])
    data = {
        "submission_id": "id-empty",
        "submitted_at": "2026-12-06T00:00:00+00:00",
        "mode": "format",
        "full_name": "Ada Candidate",
        "email": "ada@example.com",
    }

    row_number = sheets_client._append_submission_sync(service, data)

    assert row_number == 2
    values_api = service.spreadsheets.return_value.values.return_value
    update_kwargs = values_api.update.call_args.kwargs
    end_col = sheets_client._column_name(len(sheets_client.SUBMISSIONS_HEADERS))
    assert update_kwargs["range"] == f"'Submissions'!A1:{end_col}1"
    assert update_kwargs["valueInputOption"] == "RAW"
    assert update_kwargs["body"] == {"values": [sheets_client.SUBMISSIONS_HEADERS]}

    append_kwargs = values_api.append.call_args.kwargs
    assert append_kwargs["valueInputOption"] == "RAW"
    row_by_header = dict(
        zip(sheets_client.SUBMISSIONS_HEADERS, append_kwargs["body"]["values"][0])
    )
    assert row_by_header["full_name"] == "Ada Candidate"
    assert row_by_header["mode"] == "format"


def test_missing_headers_appended_at_end_without_reordering():
    existing_headers = ["full_name", "submission_id", "email"]
    service = _mock_service(existing_headers)
    data = {
        "submission_id": "id-partial",
        "submitted_at": "2026-12-06T00:00:00+00:00",
        "mode": "polish",
        "full_name": "Ada Candidate",
        "email": "ada@example.com",
        "projects": "Portfolio Site",
    }

    sheets_client._append_submission_sync(service, data)

    values_api = service.spreadsheets.return_value.values.return_value
    update_kwargs = values_api.update.call_args.kwargs
    expected_added = [
        h for h in sheets_client.SUBMISSIONS_HEADERS if h not in existing_headers
    ]
    start_col = sheets_client._column_name(len(existing_headers) + 1)
    end_col = sheets_client._column_name(
        len(existing_headers) + len(expected_added)
    )
    assert update_kwargs["range"] == f"'Submissions'!{start_col}1:{end_col}1"
    assert update_kwargs["valueInputOption"] == "RAW"
    assert update_kwargs["body"] == {"values": [expected_added]}

    final_headers = existing_headers + expected_added
    written = values_api.append.call_args.kwargs["body"]["values"][0]
    assert written[0] == "Ada Candidate"
    assert written[1] == "id-partial"
    assert written[2] == "ada@example.com"
    assert dict(zip(final_headers, written))["projects"] == "Portfolio Site"


def test_raw_preserves_leading_equals_and_events_append():
    service = _mock_service(
        sheets_client.EVENTS_HEADERS, updated_range="'Events'!A3:E3"
    )
    event = {
        "submission_id": "id-eq",
        "timestamp": "2026-12-06T00:00:00+00:00",
        "step": "polish",
        "result": "ok",
        "detail": "=cmd|' /C calc'!A0",
    }

    row_number = sheets_client._append_event_sync(service, event)

    assert row_number == 3
    append_kwargs = (
        service.spreadsheets.return_value.values.return_value.append.call_args.kwargs
    )
    assert append_kwargs["valueInputOption"] == "RAW"
    assert append_kwargs["body"]["values"][0][4] == "=cmd|' /C calc'!A0"


def test_cell_truncation_caps_long_values():
    service = _mock_service(sheets_client.SUBMISSIONS_HEADERS)
    long_text = "x" * 50000
    data = {
        "submission_id": "id-long",
        "submitted_at": "2026-12-06T00:00:00+00:00",
        "mode": "polish",
        "full_name": "Ada Candidate",
        "email": "ada@example.com",
        "projects": long_text,
    }

    sheets_client._append_submission_sync(service, data)

    written = (
        service.spreadsheets.return_value.values.return_value.append.call_args.kwargs[
            "body"
        ]["values"][0]
    )
    row_by_header = dict(zip(sheets_client.SUBMISSIONS_HEADERS, written))
    assert row_by_header["projects"].endswith("...[truncated]")
    assert len(row_by_header["projects"]) == 45000 + len("...[truncated]")
    assert row_by_header["form_json"].endswith("...[truncated]")
    assert len(row_by_header["form_json"]) == 45000 + len("...[truncated]")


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


def test_missing_header_raises_a_clear_error_on_readonly_check():
    service = _mock_service(sheets_client.SUBMISSIONS_HEADERS[:-1])

    with pytest.raises(sheets_client.MissingHeadersError, match="form_json"):
        sheets_client._read_headers(
            service, "Submissions", sheets_client.SUBMISSIONS_HEADERS
        )


def test_init_sheet_tabs_is_idempotent_and_preserves_existing_headers(capsys):
    service = MagicMock()
    spreadsheets_api = service.spreadsheets.return_value
    spreadsheets_api.get.return_value.execute.side_effect = [
        {"sheets": [{"properties": {"sheetId": 1, "title": "Submissions"}}]},
        {
            "sheets": [
                {"properties": {"sheetId": 1, "title": "Submissions"}},
                {"properties": {"sheetId": 2, "title": "Events"}},
            ]
        },
    ]
    spreadsheets_api.values.return_value.get.return_value.execute.side_effect = [
        {"values": [["full_name", "email"]]},
        {"values": []},
    ]

    lines = init_sheet.initialize_sheet_tabs(service, "sheet-123")

    assert lines[0].startswith("Submissions: headers added:")
    assert lines[1] == "Events: created"
    captured = capsys.readouterr().out
    assert "Submissions: headers added:" in captured
    assert "Events: created" in captured

    update_calls = spreadsheets_api.values.return_value.update.call_args_list
    assert update_calls[0].kwargs["range"].startswith("'Submissions'!C1:")
    assert update_calls[1].kwargs["range"] == "'Events'!A1:E1"


def test_init_sheet_tabs_handles_empty_existing_tab_and_already_ok(capsys):
    service = MagicMock()
    spreadsheets_api = service.spreadsheets.return_value
    spreadsheets_api.get.return_value.execute.return_value = {
        "sheets": [
            {"properties": {"sheetId": 1, "title": "Submissions"}},
            {"properties": {"sheetId": 2, "title": "Events"}},
        ]
    }
    spreadsheets_api.values.return_value.get.return_value.execute.side_effect = [
        {"values": []},
        {"values": [sheet_schema.EVENTS_HEADERS]},
    ]

    lines = init_sheet.initialize_sheet_tabs(service, "sheet-123")

    assert lines == ["Submissions: headers written", "Events: already OK"]
    assert "Submissions: headers written" in capsys.readouterr().out
    assert spreadsheets_api.values.return_value.update.call_count == 1


def test_status_update_self_heals_missing_status_column():
    partial_headers = [
        h for h in sheets_client.SUBMISSIONS_HEADERS if h != "status"
    ]
    service = _mock_service(partial_headers)

    sheets_client._update_submission_sync(
        service,
        5,
        status="emailed",
        failed_step="",
        model_used="gemini-2.5-flash",
    )

    values_api = service.spreadsheets.return_value.values.return_value
    update_kwargs = values_api.update.call_args.kwargs
    end_col = sheets_client._column_name(len(sheets_client.SUBMISSIONS_HEADERS))
    assert update_kwargs["range"] == f"'Submissions'!{end_col}1:{end_col}1"
    assert update_kwargs["body"] == {"values": [["status"]]}

    batch_data = values_api.batchUpdate.call_args.kwargs["body"]["data"]
    assert batch_data[0]["range"] == f"'Submissions'!{end_col}5"
    assert batch_data[0]["values"] == [["emailed"]]
