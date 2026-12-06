"""Create and format the required Google Sheets tabs."""
import logging

from app.config import settings
from app.sheet_schema import SHEET_HEADERS
from app.sheets_client import build_sheets_service, ensure_headers_sync

logger = logging.getLogger("resume_automation.sheets_init")


def initialize_sheet_tabs(service, spreadsheet_id: str) -> list[str]:
    spreadsheet = (
        service.spreadsheets()
        .get(
            spreadsheetId=spreadsheet_id,
            fields="sheets(properties(sheetId,title))",
        )
        .execute()
    )
    existing_sheets = {
        sheet["properties"]["title"]: sheet["properties"]["sheetId"]
        for sheet in spreadsheet.get("sheets", [])
    }

    missing_titles = [
        title for title in SHEET_HEADERS if title not in existing_sheets
    ]
    created_titles = set(missing_titles)
    if missing_titles:
        service.spreadsheets().batchUpdate(
            spreadsheetId=spreadsheet_id,
            body={
                "requests": [
                    {"addSheet": {"properties": {"title": title}}}
                    for title in missing_titles
                ]
            },
        ).execute()
        spreadsheet = (
            service.spreadsheets()
            .get(
                spreadsheetId=spreadsheet_id,
                fields="sheets(properties(sheetId,title))",
            )
            .execute()
        )
        existing_sheets = {
            sheet["properties"]["title"]: sheet["properties"]["sheetId"]
            for sheet in spreadsheet.get("sheets", [])
        }

    formatting_requests = []
    status_lines: list[str] = []
    for title, headers in SHEET_HEADERS.items():
        _, _, added, was_empty = ensure_headers_sync(
            service, spreadsheet_id, title, headers
        )
        if title in created_titles:
            line = f"{title}: created"
        elif was_empty:
            line = f"{title}: headers written"
        elif added:
            line = f"{title}: headers added: {', '.join(added)}"
        else:
            line = f"{title}: already OK"
        status_lines.append(line)
        print(line)

        sheet_id = existing_sheets[title]
        formatting_requests.extend(
            [
                {
                    "repeatCell": {
                        "range": {
                            "sheetId": sheet_id,
                            "startRowIndex": 0,
                            "endRowIndex": 1,
                        },
                        "cell": {
                            "userEnteredFormat": {
                                "textFormat": {"bold": True}
                            }
                        },
                        "fields": "userEnteredFormat.textFormat.bold",
                    }
                },
                {
                    "updateSheetProperties": {
                        "properties": {
                            "sheetId": sheet_id,
                            "gridProperties": {"frozenRowCount": 1},
                        },
                        "fields": "gridProperties.frozenRowCount",
                    }
                },
            ]
        )

    service.spreadsheets().batchUpdate(
        spreadsheetId=spreadsheet_id,
        body={"requests": formatting_requests},
    ).execute()
    return status_lines


def main() -> None:
    if not settings.google_sheet_id:
        raise RuntimeError("GOOGLE_SHEET_ID is not configured.")
    initialize_sheet_tabs(build_sheets_service(), settings.google_sheet_id)
    logger.info("Initialized Submissions and Events tabs.")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        main()
    except Exception:
        logger.exception("Could not initialize Google Sheets.")
        raise SystemExit(1)
