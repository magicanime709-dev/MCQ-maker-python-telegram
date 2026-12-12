import logging
import os
import tempfile
from pathlib import Path

from dotenv import load_dotenv
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application, CallbackQueryHandler, CommandHandler, ContextTypes,
    ConversationHandler, MessageHandler, filters,
)

from pdf_reader import extract_pdf_text
from quiz_generator import generate_mcqs
from quiz_manager import start_quiz, get_question, submit_answer, finish_quiz

load_dotenv()
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
MAX_PDF_MB = int(os.getenv("MAX_PDF_MB", "20"))
ASK_COUNT, WAIT_PDF = range(2)

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


def main_menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📄 Upload a PDF", callback_data="upload")]
    ])


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text(
        "👋 Welcome to PDF Quiz Generator!\n\n"
        "Send me a study PDF, and I'll create MCQs from its contents.\n\n"
        "Use /quiz to start or /help for instructions.",
        reply_markup=main_menu(),
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "How to use:\n"
        "1. Send /quiz.\n"
        "2. Upload a text-based PDF.\n"
        "3. Choose how many MCQs you want (1–50).\n"
        "4. Answer using the buttons.\n\n"
        "Commands: /start, /quiz, /cancel.\n"
        "Scanned/image-only PDFs may need OCR and are not supported in this starter version."
    )


async def quiz_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Please upload your PDF file (up to "
                                    f"{MAX_PDF_MB} MB).")
    return WAIT_PDF


async def upload_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await query.message.reply_text("Please upload your PDF file.")
    return WAIT_PDF


async def receive_pdf(update: Update, context: ContextTypes.DEFAULT_TYPE):
    document = update.message.document
    if not document:
        await update.message.reply_text("Please send the PDF as a document.")
        return WAIT_PDF

    filename = document.file_name or "study_material.pdf"
    if not filename.lower().endswith(".pdf") or document.mime_type not in (
        "application/pdf", None
    ):
        await update.message.reply_text("That doesn't look like a PDF. Please send a .pdf file.")
        return WAIT_PDF

    if document.file_size and document.file_size > MAX_PDF_MB * 1024 * 1024:
        await update.message.reply_text(f"That file is too large. Maximum size: {MAX_PDF_MB} MB.")
        return WAIT_PDF

    status = await update.message.reply_text("📖 Reading your PDF...")
    try:
        tg_file = await context.bot.get_file(document.file_id)
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            temp_path = Path(tmp.name)
        await tg_file.download_to_drive(custom_path=temp_path)
        try:
            extracted_text = extract_pdf_text(temp_path)
        finally:
            temp_path.unlink(missing_ok=True)

        if len(extracted_text.strip()) < 100:
            await status.edit_text(
                "I couldn't extract enough text. This may be a scanned PDF. "
                "Please try a text-based PDF."
            )
            return WAIT_PDF

        # Keep text in memory for this chat only. The generator chunks long documents.
        context.user_data["pdf_text"] = extracted_text
        context.user_data["pdf_name"] = filename
        context.user_data["pdf_chars"] = len(extracted_text)

        await status.edit_text(
            f"✅ Read **{filename}** successfully.\n"
            f"Extracted approximately {len(extracted_text):,} characters.\n\n"
            "How many MCQs should I generate? Send a number from 1 to 50.",
            parse_mode="Markdown",
        )
        return ASK_COUNT
    except Exception as exc:
        logger.exception("PDF processing failed")
        await status.edit_text(f"Sorry, I couldn't read that PDF: {exc}")
        return WAIT_PDF


async def receive_count(update: Update, context: ContextTypes.DEFAULT_TYPE):
    raw = (update.message.text or "").strip()
    if not raw.isdigit() or not 1 <= int(raw) <= 50:
        await update.message.reply_text("Please enter a whole number from 1 to 50.")
        return ASK_COUNT

    count = int(raw)
    text = context.user_data.get("pdf_text")
    if not text:
        await update.message.reply_text("Please upload a PDF first using /quiz.")
        return ConversationHandler.END

    status = await update.message.reply_text(
        f"🧠 Generating {count} MCQs from your PDF. This may take a little while..."
    )
    try:
        questions = await generate_mcqs(text, count)
        context.user_data["questions"] = questions
        context.user_data["quiz_state"] = start_quiz(questions)
        await status.delete()
        await send_current_question(update, context)
        return ConversationHandler.END
    except Exception as exc:
        logger.exception("Question generation failed")
        await status.edit_text(
            "I couldn't generate the quiz. Check your Gemini API key and try again.\n"
            f"Details: {exc}"
        )
        return ConversationHandler.END


async def send_current_question(update: Update, context: ContextTypes.DEFAULT_TYPE,
                                chat_id=None):
    state = context.user_data.get("quiz_state")
    question = get_question(state)
    if question is None:
        await send_results(update, context, chat_id=chat_id)
        return

    buttons = [
        [InlineKeyboardButton(f"{letter}. {option}", callback_data=f"answer:{letter}")]
        for letter, option in zip(("A", "B", "C", "D"), question["options"])
    ]
    markup = InlineKeyboardMarkup(buttons)
    text = (
        f"**Question {state['index'] + 1}/{len(context.user_data['questions'])}**\n\n"
        f"{question['question']}"
    )
    if chat_id:
        await context.bot.send_message(chat_id=chat_id, text=text,
                                       reply_markup=markup, parse_mode="Markdown")
    else:
        await update.effective_message.reply_text(
            text, reply_markup=markup, parse_mode="Markdown"
        )


async def answer_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    state = context.user_data.get("quiz_state")
    if not state or state.get("finished"):
        await query.edit_message_text("This quiz has ended. Use /quiz to start another.")
        return

    letter = query.data.split(":", 1)[1]
    result = submit_answer(state, context.user_data["questions"], letter)
    if result is None:
        await query.edit_message_text("This question has already been answered.")
        return

    question, correct = result
    chosen_index = ord(letter) - ord("A")
    correct_letter = "ABCD"[question["answer"]]
    feedback = (
        f"{'✅ Correct!' if correct else '❌ Not quite.'}\n"
        f"Correct answer: **{correct_letter}. {question['options'][question['answer']]}**"
    )
    if question.get("explanation"):
        feedback += f"\n\n{question['explanation']}"

    await query.edit_message_text(feedback, parse_mode="Markdown")
    if state["index"] >= len(context.user_data["questions"]):
        await send_results(update, context)
    else:
        await send_current_question(update, context)


async def send_results(update: Update, context: ContextTypes.DEFAULT_TYPE, chat_id=None):
    state = context.user_data["quiz_state"]
    result = finish_quiz(state)
    text = (
        "🏁 **Quiz completed!**\n\n"
        f"Score: **{result['score']}/{result['total']}**\n"
        f"Percentage: **{result['percentage']}%**\n\n"
        "Upload another PDF or use /quiz to try again."
    )
    markup = InlineKeyboardMarkup([
        [InlineKeyboardButton("🔄 New quiz", callback_data="upload")]
    ])
    if chat_id:
        await context.bot.send_message(chat_id=chat_id, text=text,
                                       reply_markup=markup, parse_mode="Markdown")
    else:
        await update.effective_chat.send_message(
            text, reply_markup=markup, parse_mode="Markdown"
        )


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text("Cancelled. Send /quiz whenever you're ready.")
    return ConversationHandler.END


async def unknown_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Send /quiz to upload a PDF, or /help for instructions.")


def main():
    if not TOKEN:
        raise RuntimeError("Missing TELEGRAM_BOT_TOKEN in .env")
    app = Application.builder().token(TOKEN).build()

    conversation = ConversationHandler(
        entry_points=[
            CommandHandler("quiz", quiz_command),
            CallbackQueryHandler(upload_button, pattern="^upload$"),
        ],
        states={
            WAIT_PDF: [MessageHandler(filters.Document.ALL, receive_pdf)],
            ASK_COUNT: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_count)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
        allow_reentry=True,
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(conversation)
    app.add_handler(CallbackQueryHandler(answer_callback, pattern=r"^answer:[ABCD]$"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, unknown_text))

    logger.info("Bot is running...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
