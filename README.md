# Resume AI — Automated Resume Builder

![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)

**Live App:** https://resume-automation-app.onrender.com

An end-to-end automation pipeline that takes form input, formats a
professional ATS-friendly resume using Google Gemini (strictly grounded in
user-supplied facts), renders it to a polished PDF in-process with WeasyPrint,
and delivers it to the candidate via the Brevo HTTPS email API — while logging
every submission to Google Sheets and notifying an admin via Telegram.

Originally prototyped as an n8n workflow, then rebuilt as a standalone
Python service (FastAPI) for full control over error handling, retries,
and deployment — with zero dependency on a hosted workflow platform.

## How it works

```
 Frontend (HTML/CSS/JS)
        │  GET /health (page load wake-up)
        │  POST /webhook/RESUME_BUILDER
        ▼
 FastAPI backend  ──▶  responds immediately (200) to the candidate
        │
        ▼  (background task)
 1. Log submission ──▶ Google Sheets
 2. Prune & prompt ──▶ Gemini API           → generates strictly grounded HTML
 3. Convert HTML   ──▶ WeasyPrint           → resume PDF (in-process subprocess)
 4. Deliver        ──▶ Email (Brevo API)  +  Telegram notification (parallel)
```

Each external call (Sheets, Gemini, Email) has its own retry policy and
isolated error handling, so a failure in one step is logged clearly without
silently breaking the rest of the pipeline.

## Features

- **Fact-grounded AI formatting** — prunes empty/placeholder inputs, prompts
  Gemini strictly as a formatter (no invented content), and checks generated
  HTML for unsupported emails, URLs, percentages, or phone numbers
- **Instant response, async processing** — the candidate isn't kept
  waiting on Gemini/PDF/email; the webhook responds immediately and the
  rest runs in the background
- **In-process PDF generation** — via WeasyPrint in a short-lived subprocess,
  with no external PDF service required; extracted PDF text is checked before
  delivery to prevent blank resumes from being emailed
- **Submission logging** — every entry recorded to Google Sheets for
  tracking and auditing
- **Dual notification** — candidate gets the resume via Brevo's HTTPS API,
  and admin gets a Telegram alert, independently of one another
- **Config-driven** — all credentials live in `.env`; zero secrets in code

## Tech stack

| Layer | Technology |
|---|---|
| Backend | Python 3.12, FastAPI, httpx |
| AI generation | Google Gemini API |
| PDF conversion | WeasyPrint (in-process subprocess) |
| Data logging | Google Sheets API (service account) |
| Email & Notifications | Brevo HTTPS API, Telegram Bot API |
| Frontend | Vanilla HTML/CSS/JS (multi-step form) |
| Resilience | Tenacity (retry/backoff on external calls) |
| Hosting | Docker on Render |

## Project structure

```
resume-automation/
├── app/
│   ├── __init__.py
│   ├── main.py             # FastAPI app, /health & webhook routes, static mount
│   ├── validators.py       # input validation, normalization & pruning
│   ├── gemini_client.py    # prompt construction, Gemini API call & grounding check
│   ├── sheets_client.py    # Google Sheets logging
│   ├── pdf_client.py       # HTML → PDF via WeasyPrint
│   ├── email_client.py     # resume delivery via Brevo HTTPS API
│   ├── telegram_client.py  # admin notification
│   ├── pipeline.py         # orchestrates the full submission flow
│   └── config.py           # centralized environment config
├── scripts/
│   └── init_sheet.py       # creates and formats the Google Sheets tabs
├── static/
│   ├── index.html
│   ├── style.css
│   └── script.js
├── tests/
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
├── .env.example
└── .gitignore
```

## Getting started

### 1. Clone and configure

```bash
git clone https://github.com/NITHESH-0010/resume-automation.git
cd resume-automation
cp .env.example .env
```

Fill in `.env` with your own credentials (all variables defined in
`app/config.py`):

| Variable | Description / Source |
|---|---|
| `GEMINI_API_KEY` | [Google AI Studio](https://aistudio.google.com) |
| `GEMINI_MODEL` | Optional Gemini model name, or comma-separated fallback models (defaults to `gemini-2.5-flash`) |
| `GOOGLE_SERVICE_ACCOUNT_FILE` | Path to Google Cloud Service Account JSON key |
| `GOOGLE_SHEET_ID` | Your target Sheet's URL ID |
| `GMAIL_ADDRESS` | Verified sender email address for Brevo |
| `BREVO_API_KEY` | Brevo API key for HTTPS email delivery |
| `TELEGRAM_BOT_TOKEN` | `@BotFather` on Telegram |
| `TELEGRAM_CHAT_ID` | `@userinfobot` on Telegram |

Place your downloaded service account key as `service-account.json` in
the project root, and share your target Google Sheet with that
account's `client_email` (Editor access).

### 2. Initialize Google Sheets

After configuring `GOOGLE_SERVICE_ACCOUNT_FILE` and `GOOGLE_SHEET_ID`, run
this once from the project root to create and format the `Submissions` and
`Events` tabs:

```bash
python -m scripts.init_sheet
```

The script creates missing tabs, writes the required headers, bolds and
freezes the header rows, and does not display service-account credentials.

### 3. Run locally

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

WeasyPrint requires Pango/Cairo/GDK-PixBuf system libraries (already
installed in the `Dockerfile` if running via Docker).

Visit `http://localhost:8000` — the form and API are served from the
same origin.

`GET /health/deep` checks Google Sheets connectivity and reports any missing
expected headers for both tabs.

### 4. Run with Docker Compose

```bash
docker compose up --build
```

## Environment variables

See [`.env.example`](.env.example) for the full list with inline
comments explaining each variable.

## Security notes

- `.env` and `service-account.json` are gitignored — never commit either
- Email delivery uses the Brevo HTTPS API (`BREVO_API_KEY`) over port 443
  rather than SMTP
- Sheets access uses a scoped service account, not a personal OAuth token

## License
Copyright (c) 2026 NITHESH
