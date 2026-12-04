import asyncio
import base64
import logging
import os
import re
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Dict, Optional
from uuid import uuid4

import yt_dlp
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatAction, ParseMode
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=[invalid URL],
)
logger = logging.getLogger("yt-bot")

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
PORT = int(os.getenv("PORT", "8080"))
MAX_TG_FILE_SIZE_MB = 49.5

YOUTUBE_URL_RE = re.compile(
    r"(https?://)?(www\.|m\.|music\.)?(youtube\.com/(watch\?v=|shorts/|live/|embed/)|youtu\.be/)[\w\-?&=%]+"
)

URL_STORE: Dict[str, str] = {}
MAX_URL_STORE = 500
COOKIE_FILE_PATH: Optional[str] = None

CLIENT_PROFILES = [
    ["android_vr", "web"],
    ["ios", "tv_embedded"],
    ["mweb", "android"],
    ["web_embedded"],
]


def init_cookie_file() -> Optional[str]:
    raw = os.getenv("YT_COOKIES", "").strip()
    b64 = os.getenv("YT_COOKIES_B64", "").strip()
    content = ""
    if b64:
        try:
            content = base64.b64decode(b64).decode("utf-8", errors="ignore")
        except Exception as exc:
            logger.warning("Failed to decode YT_COOKIES_B64: %s", exc)
    elif raw:
        content = raw.replace("\\n", "\n")
    if not content:
        return None
    path = "/tmp/yt_cookies.txt"
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    return path


class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        html = (
            "<!doctype html><html><head><meta charset='utf-8'>"
            "<title>YT Downloader Bot</title></head>"
            "<body style='font-family:sans-serif;text-align:center;padding:48px;background:#0f172a;color:#f8fafc;'>"
            "<h1>🎬 YouTube Downloader Bot</h1>"
            "<p style='color:#34d399;font-size:18px;'>● Bot Server is Online & Running</p>"
            "</body></html>"
        )
        self.wfile.write(html.encode("utf-8"))

    def log_message(self, format, *args):
        return


def start_health_server() -> None:
    server = HTTPServer(("0.0.0.0", PORT), HealthHandler)
    server.serve_forever()


def format_duration(seconds) -> str:
    if not seconds:
        return "অজানা"
    seconds = int(seconds)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def escape_html(text: str) -> str:
    return (text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def save_url_token(url: str) -> str:
    if len(URL_STORE) >= MAX_URL_STORE:
        URL_STORE.pop(next(iter(URL_STORE)), None)
    token = uuid4().hex[:10]
    URL_STORE[token] = url
    return token


def base_ydl_opts(player_clients: list[str]) -> dict:
    opts = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "geo_bypass": True,
        "nocheckcertificate": True,
        "extractor_args": {"youtube": {"player_client": player_clients}},
        "http_headers": {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
            "Accept-Language": "en-US,en;q=0.9",
        },
    }
    if COOKIE_FILE_PATH and os.path.exists(COOKIE_FILE_PATH):
        opts["cookiefile"] = COOKIE_FILE_PATH
    return opts


def fetch_video_info(url: str) -> dict:
    last_error = None
    for clients in CLIENT_PROFILES:
        opts = base_ydl_opts(clients)
        opts["skip_download"] = True
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)
                if info:
                    return info
        except Exception as exc:
            last_error = exc
            logger.warning("Metadata failed (%s): %s", clients, exc)
    raise last_error or RuntimeError("ভিডিওর তথ্য পাওয়া যায়নি।")


def download_media(url: str, mode: str, out_dir: str) -> tuple[Path, dict]:
    outtmpl = os.path.join(out_dir, "%(title).70s.%(ext)s")
    last_error = None
    for clients in CLIENT_PROFILES:
        opts = base_ydl_opts(clients)
        opts["outtmpl"] = outtmpl
        if mode == "mp3":
            opts["format"] = "bestaudio/best"
            opts["postprocessors"] = [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "192",
                }
            ]
        else:
            height = int(mode)
            opts["format"] = (
                f"bestvideo[height<={height}][ext=mp4]+bestaudio[ext=m4a]/"
                f"best[height<={height}][ext=mp4]/best[height<={height}]/best"
            )
            opts["merge_output_format"] = "mp4"
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=True)
            files = sorted(Path(out_dir).glob("*"), key=lambda p: p.stat().st_size, reverse=True)
            if files:
                return files[0], info
        except Exception as exc:
            last_error = exc
            logger.warning("Download failed (%s): %s", clients, exc)
    raise last_error or FileNotFoundError("ডাউনলোড করা ফাইলটি পাওয়া যায়নি।")


def format_friendly_error(exc: Exception) -> str:
    msg = str(exc)
    low = msg.lower()
    if "not a bot" in low or "sign in to confirm" in low or "login_required" in low:
        return (
            "❌ <b>YouTube বট-চেক (Cloud IP ব্লক)</b>\n\n"
            "YouTube এই ফ্রি ক্লাউড সার্ভারের IP থেকে সরাসরি রিকোয়েস্ট আটকে দিয়েছে।\n"
            "💡 <b>সমাধান:</b> Render → <b>Environment</b>-এ একটি এক্সট্রা YouTube অ্যাকাউন্টের "
            "Netscape cookies (<code>YT_COOKIES</code> বা <code>YT_COOKIES_B64</code>) যোগ করলেই ঠিক হয়ে যাবে।"
        )
    return f"❌ ভিডিওর তথ্য আনা যায়নি।\nকারণ: <code>{escape_html(msg[:220])}</code>"


async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = (
        "🎬 <b>YouTube Downloader Bot</b>-এ স্বাগতম!\n\n"
        "যেকোনো <b>YouTube ভিডিও বা Shorts</b>-এর লিংক এখানে পাঠান—আমি সাথে সাথে কোয়ালিটি অপশন দেখাব:\n"
        "• 📹 ভিডিও: <code>360p</code>, <code>480p</code>, <code>720p HD</code>, <code>1080p</code>\n"
        "• 🎵 অডিও: <code>MP3 (192kbps)</code>\n\n"
        "📌 <i>নোট: সর্বোচ্চ ৫০ MB পর্যন্ত ফাইল সরাসরি পাঠানো যায়।</i>"
    )
    keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("📖 ব্যবহারের নিয়ম", callback_data="help")]])
    await update.message.reply_text(text, parse_mode=ParseMode.HTML, reply_markup=keyboard)


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = (
        "📖 <b>কীভাবে ব্যবহার করবেন?</b>\n\n"
        "১. YouTube থেকে যেকোনো ভিডিও বা Shorts-এর লিংক কপি করুন।\n"
        "২. সেই লিংকটি এই চ্যাটে পেস্ট করে সেন্ড করুন।\n"
        "৩. পছন্দের কোয়ালিটি বা <b>MP3 Audio</b> বাটনে ট্যাপ করুন।"
    )
    if update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.message.reply_text(text, parse_mode=ParseMode.HTML)
    else:
        await update.message.reply_text(text, parse_mode=ParseMode.HTML)


async def handle_link(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.message
    if not message or not message.text:
        return
    match = YOUTUBE_URL_RE.search(message.text.strip())
    if not match:
        await message.reply_text("⚠️ দয়া করে একটি সঠিক YouTube ভিডিও বা Shorts লিংক পাঠান।")
        return

    url = [invalid URL](0)
    if not url.startswith("http"):
        url = "https://" + url

    status_msg = await message.reply_text("🔍 ভিডিওর তথ্য খোঁজা হচ্ছে...")
    try:
        info = await [invalid URL]_thread(fetch_video_info, url)
    except Exception as exc:
        await status_msg.edit_text(format_friendly_error(exc), parse_mode=ParseMode.HTML)
        return

    title = escape_html(info.get("title", "YouTube Video"))
    uploader = escape_html(info.get("uploader", "অজানা চ্যানেল"))
    duration = format_duration(info.get("duration"))
    thumbnail = info.get("thumbnail")
    token = save_url_token(url)

    caption = (
        f"🎬 <b>{title}</b>\n\n"
        f"👤 চ্যানেল: {uploader}\n"
        f"⏱️ সময়কাল: <code>{duration}</code>\n\n"
        "⬇️ নিচের যেকোনো কোয়ালিটি বেছে নিন:"
    )
    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("📹 360p", callback_data=f"dl|{token}|360"),
                InlineKeyboardButton("📹 480p", callback_data=f"dl|{token}|480"),
            ],
            [
                InlineKeyboardButton("🎬 720p HD", callback_data=f"dl|{token}|720"),
                InlineKeyboardButton("🎬 1080p FHD", callback_data=f"dl|{token}|1080"),
            ],
            [InlineKeyboardButton("🎵 MP3 Audio (192k)", callback_data=f"dl|{token}|mp3")],
            [InlineKeyboardButton("❌ বাতিল করুন", callback_data=f"cancel|{token}")],
        ]
    )

    try:
        if thumbnail:
            await message.reply_photo(photo=thumbnail, caption=caption, parse_mode=ParseMode.HTML, reply_markup=keyboard)
            await status_msg.delete()
        else:
            await status_msg.edit_text(caption, parse_mode=ParseMode.HTML, reply_markup=keyboard)
    except Exception:
        await status_msg.edit_text(caption, parse_mode=ParseMode.HTML, reply_markup=keyboard)


async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query or not [invalid URL]:
        return
    if [invalid URL] == "help":
        await help_cmd(update, context)
        return

    parts = query.data.split("|")
    action = parts[0]
    if action == "cancel":
        await query.answer("বাতিল করা হয়েছে")
        if len(parts) > 1:
            URL_STORE.pop(parts[1], None)
        try:
            await query.message.delete()
        except Exception:
            pass
        return

    if action != "dl" or len(parts) != 3:
        await query.answer()
        return

    token, mode = parts[1], parts[2]
    url = URL_STORE.get(token)
    if not url:
        await query.answer("লিংকের মেয়াদ শেষ হয়ে গেছে। আবার লিংক পাঠান।", show_alert=True)
        return

    label = "MP3 Audio" if mode == "mp3" else f"{mode}p Video"
    await query.answer(f"{label} ডাউনলোড শুরু হচ্ছে...")
    progress_msg = await query.message.reply_text(
        f"⏳ <b>{label}</b> ডাউনলোড ও প্রসেস হচ্ছে... অপেক্ষা করুন।",
        parse_mode=ParseMode.HTML,
    )
    chat_id = [invalid URL]_id

    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            file_path, info = await [invalid URL]_thread(download_media, url, mode, tmpdir)
            size_mb = file_path.stat().st_size / (1024 * 1024)
            if size_mb > MAX_TG_FILE_SIZE_MB:
                await progress_msg.edit_text(
                    f"⚠️ ফাইলটির সাইজ <b>{size_mb:.1f} MB</b> (সর্বোচ্চ সীমা ৫০ MB)। কম কোয়ালিটি বা MP3 চেষ্টা করুন।",
                    parse_mode=ParseMode.HTML,
                )
                return

            await progress_msg.edit_text(f"📤 আপলোড হচ্ছে ({size_mb:.1f} MB)...")
            title = info.get("title", "YouTube Media")

            if mode == "mp3":
                await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.UPLOAD_VOICE)
                with open(file_path, "rb") as audio_file:
                    await context.bot.send_audio(
                        chat_id=chat_id,
                        audio=audio_file,
                        title=title[:64],
                        performer=info.get("uploader", "YouTube")[:64],
                        caption=f"🎵 {title}",
                        read_timeout=120,
                        write_timeout=120,
                    )
            else:
                await [invalid URL].send_chat_action(chat_id=chat_id, action=ChatAction.UPLOAD_VIDEO)
                with open(file_path, "rb") as video_file:
                    await context.bot.send_video(
                        chat_id=chat_id,
                        video=video_file,
                        caption=f"🎬 {title} ({mode}p)",
                        supports_streaming=True,
                        read_timeout=180,
                        write_timeout=180,
                    )
            await progress_msg.delete()
    except Exception as exc:
        logger.exception("Download/upload failed")
        await progress_msg.edit_text(format_friendly_error(exc), parse_mode=ParseMode.HTML)


def main() -> None:
    global COOKIE_FILE_PATH
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN environment variable সেট করা নেই!")
    COOKIE_FILE_PATH = init_cookie_file()
    threading.Thread(target=start_health_server, daemon=True).start()

    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CallbackQueryHandler(handle_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_link))
    [invalid URL]_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
