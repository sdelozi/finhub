"""
Google Sheets export module for FinHub.
Requires credentials.json from Google Cloud Console in the backend/ directory.
"""
from __future__ import annotations

import calendar
import os
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from models import Transaction
    from schemas import MonthlySummary, ExportResult

SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
CREDS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "credentials.json")
TOKEN_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "token.json")


def _get_sheets_service():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    creds = None
    if os.path.exists(TOKEN_PATH):
        creds = Credentials.from_authorized_user_file(TOKEN_PATH, SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists(CREDS_PATH):
                raise FileNotFoundError(
                    "credentials.json not found. Download it from Google Cloud Console "
                    "and place it in the backend/ directory."
                )
            flow = InstalledAppFlow.from_client_secrets_file(CREDS_PATH, SCOPES)
            creds = flow.run_local_server(port=0)

        with open(TOKEN_PATH, "w") as token_file:
            token_file.write(creds.to_json())

    return build("sheets", "v4", credentials=creds)


def export_month_to_sheets(
    month: int,
    year: int,
    transactions: list,
    summary,
    spreadsheet_id: str | None = None,
):
    from schemas import ExportResult
    from categorizer import BIG_BOX_CATEGORIES

    service = _get_sheets_service()
    sheet_name = f"{year}-{month:02d}"
    month_label = f"{calendar.month_name[month]} {year}"

    # Build the data rows
    rows: list[list] = []
    rows.append([f"FinHub Export — {month_label}"])
    rows.append([])

    # Summary section
    rows.append(["Total Spent", "Total Income", "Net", "Starting Balance", "Ending Balance"])
    rows.append([
        summary.total_spent,
        summary.total_income,
        summary.net,
        summary.starting_balance or "",
        summary.ending_balance or "",
    ])
    rows.append([])

    # Category breakdown
    rows.append(["Category", "Amount"])
    sorted_cats = sorted(summary.by_category.items(), key=lambda x: x[1])
    for cat, amt in sorted_cats:
        rows.append([cat, amt])
    rows.append([])

    # Big Box breakdown
    big_box = {cat: summary.by_category.get(cat, 0) for cat in BIG_BOX_CATEGORIES}
    rows.append(["Amazon", "Walmart", "Target", "Sam's Club", "Combined Total"])
    rows.append([
        big_box.get("Amazon", 0),
        big_box.get("Walmart", 0),
        big_box.get("Target", 0),
        big_box.get("Sam's Club", 0),
        summary.big_box_total,
    ])
    rows.append([])

    # Transactions
    rows.append(["Date", "Account", "Merchant", "Amount", "Category", "Notes"])
    for t in transactions:
        rows.append([
            str(t.date),
            t.account.name,
            t.display_name,
            t.amount,
            t.category,
            t.notes or "",
        ])

    if spreadsheet_id:
        # Add a new sheet tab to existing spreadsheet
        service.spreadsheets().batchUpdate(
            spreadsheetId=spreadsheet_id,
            body={"requests": [{"addSheet": {"properties": {"title": sheet_name}}}]},
        ).execute()

        service.spreadsheets().values().update(
            spreadsheetId=spreadsheet_id,
            range=f"'{sheet_name}'!A1",
            valueInputOption="USER_ENTERED",
            body={"values": rows},
        ).execute()

        url = f"https://docs.google.com/spreadsheets/d/{spreadsheet_id}"
    else:
        # Create new spreadsheet
        spreadsheet = service.spreadsheets().create(
            body={
                "properties": {"title": f"FinHub — {month_label}"},
                "sheets": [{"properties": {"title": sheet_name}}],
            }
        ).execute()

        spreadsheet_id = spreadsheet["spreadsheetId"]

        service.spreadsheets().values().update(
            spreadsheetId=spreadsheet_id,
            range=f"'{sheet_name}'!A1",
            valueInputOption="USER_ENTERED",
            body={"values": rows},
        ).execute()

        url = spreadsheet["spreadsheetUrl"]

    # Apply formatting (bold headers, currency, coloring)
    _apply_formatting(service, spreadsheet_id, sheet_name, len(rows))

    return ExportResult(spreadsheet_url=url, sheet_name=sheet_name)


def _apply_formatting(service, spreadsheet_id: str, sheet_name: str, total_rows: int):
    """Apply basic formatting: bold title/headers, auto-resize columns."""
    # Get sheet ID
    meta = service.spreadsheets().get(spreadsheetId=spreadsheet_id).execute()
    sheet_id = None
    for s in meta.get("sheets", []):
        if s["properties"]["title"] == sheet_name:
            sheet_id = s["properties"]["sheetId"]
            break

    if sheet_id is None:
        return

    requests = [
        # Bold row 1 (title)
        {
            "repeatCell": {
                "range": {"sheetId": sheet_id, "startRowIndex": 0, "endRowIndex": 1},
                "cell": {"userEnteredFormat": {"textFormat": {"bold": True, "fontSize": 14}}},
                "fields": "userEnteredFormat.textFormat",
            }
        },
        # Auto-resize columns
        {
            "autoResizeDimensions": {
                "dimensions": {
                    "sheetId": sheet_id,
                    "dimension": "COLUMNS",
                    "startIndex": 0,
                    "endIndex": 10,
                }
            }
        },
    ]

    service.spreadsheets().batchUpdate(
        spreadsheetId=spreadsheet_id,
        body={"requests": requests},
    ).execute()
