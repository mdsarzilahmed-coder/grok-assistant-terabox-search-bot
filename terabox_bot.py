#!/usr/bin/env python3
import os
import re
import logging
from html import escape
from urllib.parse import quote_plus

import requests
from bs4 import BeautifulSoup
from telegram import (
    Update,
    InlineQueryResultArticle,
    InputTextMessageContent,
)
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    InlineQueryHandler,
    ContextTypes,
)

# --------------------------------------------------------------------------- #
# CONFIGURATION
# --------------------------------------------------------------------------- #
TOKEN = os.getenv("BOT_TOKEN")  # Gets token from Render environment
if not TOKEN:
    raise ValueError("BOT_TOKEN environment variable is required!")

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/129.0.0.0 Safari/537.36"
)
SEARCH_URL = "https://www.terabox.com/main?s={query}"
MAX_RESULTS = 10
CACHE_TTL = 300

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)

# --------------------------------------------------------------------------- #
# Helper: scrape TeraBox public search
# --------------------------------------------------------------------------- #
def search_terabox(query: str):
    if not query.strip():
        return []

    url = SEARCH_URL.format(query=quote_plus(query.strip()))
    headers = {"User-Agent": USER_AGENT}
    try:
        r = requests.get(url, headers=headers, timeout=12)
        r.raise_for_status()
    except Exception as e:
        logger.error(f"Request error: {e}")
        return []

    soup = BeautifulSoup(r.text, "lxml")
    results = []
    for item in soup.select("div.list-item"):
        a = item.select_one("a.title")
        if not a:
            continue
        title = a.get_text(strip=True)
        href = a.get("href")
        if not href or not href.startswith("http"):
            href = "https://www.terabox.com" + href
        size_span = item.select_one("span.size")
        size = size_span.get_text(strip=True) if size_span else "—"
        results.append({"title": title, "url": href, "size": size})
        if len(results) >= MAX_RESULTS:
            break
    return results

# --------------------------------------------------------------------------- #
# Bot Handlers
# --------------------------------------------------------------------------- #
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🔍 **TeraBox Search Bot**\n\n"
        "Type `@YourBotName keyword` in any chat to search public TeraBox files.\n"
        "Example: `@YourBotName python tutorial`"
    )

async def inline_query(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.inline_query.query.strip()
    if not query:
        return

    results_list = search_terabox(query)
    inline_results = []
    for idx, res in enumerate(results_list):
        text = (
            f"<b>{escape(res['title'])}</b>\n"
            f"📏 {escape(res['size'])}\n"
            f"🔗 <a href='{res['url']}'>Open in TeraBox</a>"
        )
        inline_results.append(
            InlineQueryResultArticle(
                id=str(idx),
                title=res["title"],
                description=res["size"],
                thumb_url="https://www.terabox.com/favicon.ico",
                input_message_content=InputTextMessageContent(
                    message_text=text, parse_mode="HTML", disable_web_page_preview=False
                ),
            )
        )

    if not inline_results:
        inline_results.append(
            InlineQueryResultArticle(
                id="nope",
                title="No public files found",
                input_message_content=InputTextMessageContent(
                    "😔 No public TeraBox files match your search."
                ),
            )
        )

    await update.inline_query.answer(inline_results, cache_time=CACHE_TTL)

# --------------------------------------------------------------------------- #
# Webhook Setup for Render
# --------------------------------------------------------------------------- #
async def webhook_update(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # Handle updates via webhook
    if update.message:
        await start(update, context)
    elif update.inline_query:
        await inline_query(update, context)

def main():
    app = ApplicationBuilder().token(TOKEN).concurrent_updates(True).build()

    # For webhook mode on Render
    port = int(os.environ.get("PORT", 8443))
    app.run_webhook(
        listen="0.0.0.0",
        port=port,
        url_path=TOKEN,
        webhook_url=f"https://{os.environ.get('RENDER_EXTERNAL_HOSTNAME')}/{TOKEN}",
    )

if __name__ == "__main__":
    main()
