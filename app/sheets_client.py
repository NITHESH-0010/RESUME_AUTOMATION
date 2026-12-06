"""Google Sheets submission and pipeline-event logging."""
import asyncio
import json
import logging
import re
from datetime import datetime, timezone
from typing import Any

from google.oauth2 import service_account
from googleapiclient.discovery import build

from app.config import settings
from app.sheet_schema import (
    EVENTS_HEADERS,
    FORM_FIELDS,
    RESUME_DATA_FIELDS,
    SHEET_HEADERS,
    SUBMISSIONS_HEADERS,
)

logger = logging.getLogger("resume_automation.sheets")

SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
MAX_CELL_CHARS = 45000
TRUNCATION_SUFFIX = "...[truncated]"


class SheetsError(RuntimeError):
    pass


class MissingHeadersError(SheetsError):
    def __init__(self, sheet_name: str, missing_headers: list[str]):
        self.sheet_name = sheet_name
        self.missing_headers = missing_headers
        super().__init__(
            f"Google Sheet tab {sheet_name!r} is missing expected header(s): "
            f"{', '.join(missing_headers)}."
        )


def build_sheets_service():
    if not settings.google_service_account_file or not settings.google_sheet_id:
        raise SheetsError(
            "GOOGLE_SERVICE_ACCOUNT_FILE or GOOGLE_SHEET_ID is not configured."
        )

    credentials = service_account.Credentials.from_service_account_file(
        settings.google_service_account_file, scopes=SCOPES
    )
    return build("sheets", "v4", credentials=credentials, cache_discovery=False)


def _sheet_range(sheet_name: str, cell_range: str) -> str:
    return f"'{sheet_name}'!{cell_range}"


def _column_name(column_number: int) -> str:
    name = ""
    while column_number:
        column_number, remainder = divmod(column_number - 1, 26)
        name = chr(65 + remainder) + name
    return name


def _truncate_cell(value: Any) -> str:
    text = "" if value is None else str(value)
    if len(text) <= MAX_CELL_CHARS:
        return text
    return text[:MAX_CELL_CHARS] + TRUNCATION_SUFFIX


def _fetch_row1_headers(
    service: Any, spreadsheet_id: str, sheet_name: str
) -> list[str]:
    response = (
        service.spreadsheets()
        .values()
        .get(
            spreadsheetId=spreadsheet_id,
            range=_sheet_range(sheet_name, "1:1"),
        )
        .execute()
    )
    raw_headers = response.get("values", [[]])
    headers = [str(header).strip() for header in raw_headers[0]] if raw_headers else []
    while headers and not headers[-1]:
        headers.pop()
    return headers


def _read_headers(
    service: Any, sheet_name: str, expected_headers: list[str]
) -> tuple[list[str], dict[str, int]]:
    headers = _fetch_row1_headers(service, settings.google_sheet_id, sheet_name)
    header_map = {header: index + 1 for index, header in enumerate(headers) if header}
    missing = [header for header in expected_headers if header not in header_map]
    if missing:
        raise MissingHeadersError(sheet_name, missing)
    return headers, header_map


def ensure_headers_sync(
    service: Any,
    spreadsheet_id: str,
    sheet_name: str,
    expected_headers: list[str],
) -> tuple[list[str], dict[str, int], list[str], bool]:
    """Ensure row 1 has all expected headers without reordering existing columns."""
    headers = _fetch_row1_headers(service, spreadsheet_id, sheet_name)
    was_empty = not headers
    added: list[str] = []

    if was_empty:
        end_column = _column_name(len(expected_headers))
        (
            service.spreadsheets()
            .values()
            .update(
                spreadsheetId=spreadsheet_id,
                range=_sheet_range(sheet_name, f"A1:{end_column}1"),
                valueInputOption="RAW",
                body={"values": [list(expected_headers)]},
            )
            .execute()
        )
        headers = list(expected_headers)
    else:
        existing_set = {header for header in headers if header}
        added = [header for header in expected_headers if header not in existing_set]
        if added:
            start_column = _column_name(len(headers) + 1)
            end_column = _column_name(len(headers) + len(added))
            (
                service.spreadsheets()
                .values()
                .update(
                    spreadsheetId=spreadsheet_id,
                    range=_sheet_range(sheet_name, f"{start_column}1:{end_column}1"),
                    valueInputOption="RAW",
                    body={"values": [added]},
                )
                .execute()
            )
            headers = headers + added

    header_map = {header: index + 1 for index, header in enumerate(headers) if header}
    return headers, header_map, added, was_empty


def _serialize_resume_data(data: dict) -> str:
    resume_data = {
        field: data[field] for field in RESUME_DATA_FIELDS if field in data
    }
    return json.dumps(resume_data, ensure_ascii=False)


def _append_row_sync(
    service: Any, sheet_name: str, expected_headers: list[str], values: dict
) -> int:
    headers, _, _, _ = ensure_headers_sync(
        service, settings.google_sheet_id, sheet_name, expected_headers
    )
    row = [_truncate_cell(values.get(header, "")) for header in headers]
    end_column = _column_name(len(headers))
    response = (
        service.spreadsheets()
        .values()
        .append(
            spreadsheetId=settings.google_sheet_id,
            range=_sheet_range(sheet_name, f"A:{end_column}"),
            valueInputOption="RAW",
            insertDataOption="INSERT_ROWS",
            body={"values": [row]},
        )
        .execute()
    )
    updated_range = response.get("updates", {}).get("updatedRange", "")
    match = re.search(r"!\$?[A-Z]+\$?(\d+)", updated_range)
    if not match:
        raise SheetsError(
            f"Google Sheets did not return the appended row number for {sheet_name}."
        )
    return int(match.group(1))


def _append_submission_sync(service: Any, data: dict) -> int:
    values = {
        "submission_id": data["submission_id"],
        "submitted_at": data.get("submitted_at", ""),
        "mode": data.get("mode", ""),
        "status": "received",
        "failed_step": "",
        "model_used": "",
        "form_json": _serialize_resume_data(data),
    }
    for field in FORM_FIELDS:
        values[field] = data.get(field, "")
    return _append_row_sync(
        service, "Submissions", SUBMISSIONS_HEADERS, values
    )


def _update_submission_sync(
    service: Any,
    row_number: int,
    *,
    status: str,
    failed_step: str,
    model_used: str,
) -> None:
    _, header_map, _, _ = ensure_headers_sync(
        service, settings.google_sheet_id, "Submissions", SUBMISSIONS_HEADERS
    )
    updates = [
        {
            "range": _sheet_range(
                "Submissions", f"{_column_name(header_map[field])}{row_number}"
            ),
            "values": [[_truncate_cell(value)]],
        }
        for field, value in (
            ("status", status),
            ("failed_step", failed_step),
            ("model_used", model_used),
        )
    ]
    (
        service.spreadsheets()
        .values()
        .batchUpdate(
            spreadsheetId=settings.google_sheet_id,
            body={"valueInputOption": "RAW", "data": updates},
        )
        .execute()
    )


def _append_event_sync(service: Any, event: dict) -> int:
    values = {
        "submission_id": event["submission_id"],
        "timestamp": event["timestamp"],
        "step": event["step"],
        "result": event["result"],
        "detail": event["detail"],
    }
    return _append_row_sync(service, "Events", EVENTS_HEADERS, values)


def _append_submission_from_settings(data: dict) -> int:
    return _append_submission_sync(build_sheets_service(), data)


def _update_submission_from_settings(
    row_number: int, *, status: str, failed_step: str, model_used: str
) -> None:
    _update_submission_sync(
        build_sheets_service(),
        row_number,
        status=status,
        failed_step=failed_step,
        model_used=model_used,
    )


def _append_event_from_settings(event: dict) -> int:
    return _append_event_sync(build_sheets_service(), event)


def _check_sheet_health_sync() -> dict:
    try:
        service = build_sheets_service()
    except Exception:
        logger.exception("Could not connect to Google Sheets for deep health check.")
        return {
            "status": "error",
            "sheets": {},
            "error": "Google Sheets is unavailable or not configured.",
        }

    sheet_results = {}
    for sheet_name, expected_headers in SHEET_HEADERS.items():
        try:
            _read_headers(service, sheet_name, expected_headers)
        except MissingHeadersError as exc:
            logger.error("%s", exc)
            sheet_results[sheet_name] = {
                "status": "error",
                "missing_headers": exc.missing_headers,
            }
        except Exception:
            logger.exception("Could not check headers for Google Sheet tab %s.", sheet_name)
            sheet_results[sheet_name] = {
                "status": "error",
                "missing_headers": [],
                "error": "Could not read the header row.",
            }
        else:
            sheet_results[sheet_name] = {
                "status": "ok",
                "missing_headers": [],
            }

    overall_status = (
        "ok"
        if all(result["status"] == "ok" for result in sheet_results.values())
        else "error"
    )
    return {"status": overall_status, "sheets": sheet_results}


async def check_sheet_health() -> dict:
    return await asyncio.to_thread(_check_sheet_health_sync)


async def append_submission(data: dict) -> int | None:
    try:
        row_number = await asyncio.to_thread(_append_submission_from_settings, data)
        logger.info(
            "Logged submission %s to Google Sheets row %s.",
            data["submission_id"],
            row_number,
        )
        return row_number
    except Exception:
        logger.exception(
            "Could not append submission %s to Google Sheets.",
            data.get("submission_id"),
        )
        return None


async def update_submission(
    row_number: int | None,
    *,
    status: str,
    failed_step: str = "",
    model_used: str = "",
) -> None:
    if row_number is None:
        return
    try:
        await asyncio.to_thread(
            _update_submission_from_settings,
            row_number,
            status=status,
            failed_step=failed_step,
            model_used=model_used,
        )
    except Exception:
        logger.exception("Could not update Google Sheets row %s.", row_number)


async def append_event(
    submission_id: str, step: str, result: str, detail: str
) -> None:
    event = {
        "submission_id": submission_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "step": step,
        "result": result,
        "detail": detail,
    }
    try:
        await asyncio.to_thread(_append_event_from_settings, event)
    except Exception:
        logger.exception(
            "Could not append %s event for submission %s to Google Sheets.",
            step,
            submission_id,
        )
