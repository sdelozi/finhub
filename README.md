# FinHub — Centralized Personal Finance Dashboard

A local web app that aggregates monthly statements from Chase, Discover, Apple Card, Capital One, Citi, and 1st MidAmerica Credit Union into a single unified dashboard with auto-categorization, trend tracking, and Google Sheets export.

## Prerequisites

- **Python 3.11+**
- **Node.js 18+**

## Quick Start

### 1. Backend

```bash
cd backend
pip install -r requirements.txt
python -m uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

### 2. Frontend

```bash
cd frontend
npm install
npm run dev
```

### 3. Open the app

Navigate to **http://localhost:5173**

## Usage

1. **Upload** — Drag-and-drop your monthly CSV, OFX, QFX, or PDF statement files. The app auto-detects the source bank/card.
2. **Transactions** — View all transactions sorted by date. Change categories with the inline dropdown.
3. **Dashboard** — See monthly summaries, category breakdowns, bank balance tracking, and a 6-month trend chart.
4. **Export** — Download a local consolidated CSV from `GET /api/export/csv`, or push a month to Google Sheets.

## Supported Statement Formats

| Institution       | Formats                      | Detection                                          |
| ----------------- | ---------------------------- | -------------------------------------------------- |
| 1st MidAmerica CU | PDF, OFX/QFX, CSV            | Content (PDF text, OFX extension, CSV headers)     |
| Capital One Savor | PDF, CSV                     | Content (PDF text, CSV headers `Card No.`)         |
| Apple Card        | PDF                          | Content                                            |
| Discover          | PDF, CSV                     | Content (PDF text, CSV header `Trans. Date`)       |
| Citi              | PDF                          | Content                                            |
| Chase Prime Visa  | PDF                          | Content                                            |

Files are never identified by file name. CSV parsers exist only where a real sample was verified (Discover); Capital One and 1st MidAmerica CSV are unverified.

## Google Sheets Export Setup

1. Go to [console.cloud.google.com](https://console.cloud.google.com)
2. Enable the **Google Sheets API**
3. Create **OAuth 2.0 credentials** (Desktop app type)
4. Download `credentials.json` → place in `backend/`
5. On first export, a browser window will open for authorization
6. The token is cached locally in `backend/token.json`

## Categories

Grocery · Restaurants · Retail · Pharmacy · Gas · Utilities · Rent · Subscriptions · Apple / iCloud · Insurance · Walmart · Target · Amazon · Sam's Club · Extra Income · Internal Transfer · Misc

**Big Box Stores** is a computed roll-up of Walmart + Target + Amazon + Sam's Club.

## Security

- The backend binds to `127.0.0.1` only — not exposed to the network
- All data stays local in `data/finhub.db` (SQLite)
- No financial data is sent externally except via explicit Google Sheets export
