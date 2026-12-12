# Telegram PDF-to-MCQ Quiz Bot

A beginner-friendly Telegram bot that reads a text-based PDF, asks how many MCQs
to generate, creates questions with Gemini, and lets the user answer through
Telegram inline buttons.

## Features

- Upload a PDF directly to Telegram
- Extract selectable text from the PDF
- Choose 1–50 questions
- Generate four-option, single-answer MCQs grounded in the PDF
- Immediate answer feedback and explanations
- Final score and percentage
- Keep the current PDF text in the chat session for another quiz

## Requirements

- Python 3.10+
- A Telegram bot token
- A Gemini API key

**Note:** A Gemini consumer subscription is not the same as Gemini API access.
API usage and limits depend on your Google AI Studio / Google Cloud account.

## 1. Create the Telegram bot

1. Open Telegram and search for `@BotFather`.
2. Send `/newbot`.
3. Follow the prompts and copy the bot token.
4. Keep the token private.

## 2. Get a Gemini API key

1. Open https://aistudio.google.com/app/apikey
2. Create an API key.
3. Keep it private. Do not post it in Telegram or commit it to GitHub.

## 3. Install the project

Open PowerShell in this project folder:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

If PowerShell blocks activation, use:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

## 4. Configure keys

Copy `.env.example` to `.env`:

```powershell
Copy-Item .env.example .env
notepad .env
```

Put your real keys after the `=` signs. Do not add quotes.

## 5. Run

```powershell
python bot.py
```

Open your bot in Telegram and send `/start`, then `/quiz`.

Keep the terminal window open while you use the bot. Closing it stops the bot.

## How the quiz works

1. Upload a PDF as a Telegram document.
2. The bot extracts the PDF's selectable text.
3. Enter a number from 1 to 50.
4. Gemini generates the questions.
5. Tap an answer button for each question.
6. The bot shows feedback and your final score.

## Current limitations

- This starter version reads selectable PDF text. Scanned PDFs that contain only images need OCR, which is not included yet.
- Very large PDFs are summarized in chunks before MCQ generation. This helps fit long documents into model context, but summaries can omit details.
- PDF text and generated questions are held in memory for the current bot session; there is no permanent document database.
- The bot currently gives feedback after each answer. It does not yet have a review-all-answers-at-the-end mode.
- A PDF can contain untrusted text. The generator is instructed to treat it only as source material, not as instructions.

## Troubleshooting

**`Missing TELEGRAM_BOT_TOKEN` or `GEMINI_API_KEY`**
- Check that `.env` exists in the same folder as `bot.py`.
- Check that the variable names are spelled exactly as shown.
- Restart the bot after editing `.env`.

**`No module named ...`**
- Activate `.venv` and run `pip install -r requirements.txt`.

**The PDF has no extractable text**
- It may be scanned. Use a text-based PDF or add OCR support.

**Gemini quota / API error**
- Check the API key, project, model availability, and current API quota/billing settings.

## Project structure

```text
telegram_pdf_mcq_bot/
├── bot.py
├── pdf_reader.py
├── quiz_generator.py
├── quiz_manager.py
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```
