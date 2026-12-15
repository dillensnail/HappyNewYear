"""Тайный Санта: бот Telegram + сервер мини-приложения в одном процессе."""
import asyncio
import hashlib
import hmac
import json
import logging
import os
import sqlite3
import time
from pathlib import Path
from urllib.parse import parse_qsl

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import (InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton,
                           MenuButtonWebApp, Message, ReplyKeyboardMarkup, WebAppInfo)
from aiohttp import web

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
ADMIN_ID = int(os.environ.get("ADMIN_ID", "8448903051"))
WEBAPP_URL = os.environ.get("WEBAPP_URL", "").strip().rstrip("/")
if WEBAPP_URL and not WEBAPP_URL.startswith("http"):
    WEBAPP_URL = "https://" + WEBAPP_URL
DB_PATH = os.environ.get("DB_PATH", "santa.db")
PORT = int(os.environ.get("PORT", "8080"))
ROOT = Path(__file__).resolve().parent
VERSION = "версия 6"


def find_page():
    """Ищет index.html в любой папке проекта, регистр букв не важен."""
    found = [p for p in ROOT.rglob("*")
             if p.name.lower() == "index.html" and p.is_file()
             and not any(part.startswith(".") for part in p.relative_to(ROOT).parts)]
    return min(found, key=lambda p: len(p.parts), default=None)

BTN_WISH = "🎁 Загадать желание"
BTN_SANTA = "🎅 Стать Сантой"
BTN_KIND = "💌 Обменяться добрыми словами"
BTN_SKIP = "↩️ Отмена"
MENU = ReplyKeyboardMarkup(
    keyboard=[[KeyboardButton(text=BTN_WISH), KeyboardButton(text=BTN_SANTA)],
              [KeyboardButton(text=BTN_KIND)], [KeyboardButton(text=BTN_SKIP)]],
    resize_keyboard=True)

# approved: -1 значит скрыто создателем
SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, state TEXT);
CREATE TABLE IF NOT EXISTS wishes(id INTEGER PRIMARY KEY, author_id INTEGER, wish_text TEXT,
  santa_id INTEGER, done INTEGER DEFAULT 0, approved INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS gifts(id INTEGER PRIMARY KEY, wish_id INTEGER, sender_id INTEGER,
  recipient_id INTEGER, content_type TEXT, text TEXT, file_id TEXT,
  seen INTEGER DEFAULT 0, thanked INTEGER DEFAULT 0, approved INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, sender_id INTEGER,
  recipient_id INTEGER, content_type TEXT DEFAULT 'text', text TEXT, file_id TEXT,
  seen INTEGER DEFAULT 0, thanked INTEGER DEFAULT 0, approved INTEGER DEFAULT 1);
"""
db = sqlite3.connect(DB_PATH)
db.row_factory = sqlite3.Row
db.executescript(SCHEMA)
for column in ("username TEXT", "banned INTEGER DEFAULT 0"):
    try:
        db.execute(f"ALTER TABLE users ADD COLUMN {column}")
    except sqlite3.OperationalError:
        pass  # колонка уже есть
router = Router()


def run(sql, *args):
    with db:
        return db.execute(sql, args)


def one(sql, *args):
    return db.execute(sql, args).fetchone()


def set_state(user_id, state):
    run("INSERT INTO users(id,state) VALUES(?,?) "
        "ON CONFLICT(id) DO UPDATE SET state=excluded.state", user_id, state)


def remember(user):
    run("INSERT INTO users(id,username) VALUES(?,?) "
        "ON CONFLICT(id) DO UPDATE SET username=excluded.username", user.id, user.username)


def is_banned(user_id):
    return bool(one("SELECT 1 FROM users WHERE id=? AND banned=1", user_id))


def who(user_id):
    """Подпись отправителя. Показывается только создателю."""
    user = one("SELECT username FROM users WHERE id=?", user_id)
    name = f"@{user['username']}" if user and user["username"] else "без @"
    return f"{name} · id {user_id}"


async def guard(handler, message, data):
    remember(message.from_user)
    if is_banned(message.from_user.id):
        await message.answer("Доступ к боту закрыт.")
        return
    return await handler(message, data)


def open_button(kind, item_id):
    if not WEBAPP_URL:
        return None
    url = f"{WEBAPP_URL}/?type={kind}&delivery_id={item_id}"
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Открыть ✨", web_app=WebAppInfo(url=url))]])


async def notify(bot, user_id, text, markup=None):
    try:
        await bot.send_message(user_id, text, reply_markup=markup)
    except Exception:
        logging.exception("Не удалось написать пользователю %s", user_id)


async def give_task(bot, user_id):
    """Выдаёт пользователю чужое желание. True, если задание есть."""
    wish = one("SELECT * FROM wishes WHERE santa_id=? AND done=0 AND approved=1", user_id)
    if not wish:
        wish = one("SELECT * FROM wishes WHERE santa_id IS NULL AND done=0 AND approved=1 "
                   "AND author_id!=? ORDER BY id LIMIT 1", user_id)
        if not wish:
            return False
        run("UPDATE wishes SET santa_id=? WHERE id=?", user_id, wish["id"])
    set_state(user_id, "gift")
    await notify(bot, user_id,
                 f"🎅 Тебе выпало желание:\n\n{wish['wish_text']}\n\n"
                 "Пришли одним сообщением рисунок, фото, видео, гифку или текст. "
                 "Подпись к картинке тоже дойдёт.")
    return True


async def deliver_gift(bot, wish, sender_id, content_type, text, file_id, source=None):
    gift_id = run(
        "INSERT INTO gifts(wish_id,sender_id,recipient_id,content_type,text,file_id) "
        "VALUES(?,?,?,?,?,?)",
        wish["id"], sender_id, wish["author_id"], content_type, text, file_id).lastrowid
    run("UPDATE wishes SET done=1 WHERE id=?", wish["id"])
    await notify(bot, wish["author_id"], "🎁 Тебе пришёл подарок от тайного Санты!",
                 open_button("gift", gift_id))
    # Аудио и файлы страница не показывает, а без WEBAPP_URL нет кнопки: шлём в чат
    if source and (content_type in ("voice", "audio", "document") or not WEBAPP_URL):
        try:
            await source.copy_to(wish["author_id"])
        except Exception:
            logging.exception("Не удалось переслать подарок")
    elif not WEBAPP_URL and text:
        await notify(bot, wish["author_id"], text)


async def match_words(bot):
    """Раздаёт добрые слова: каждый получает столько же, сколько отправил."""
    waiting = db.execute("SELECT * FROM messages WHERE recipient_id IS NULL "
                         "AND approved=1 ORDER BY id").fetchall()
    for msg in waiting:
        # Кому должны: отправил больше, чем получил, и это не автор письма
        user = one(
            "SELECT s.sender_id AS id FROM messages s WHERE s.approved=1 AND s.sender_id!=? "
            "GROUP BY s.sender_id HAVING COUNT(*) > "
            "(SELECT COUNT(*) FROM messages r WHERE r.recipient_id=s.sender_id) "
            "ORDER BY MIN(s.id) LIMIT 1", msg["sender_id"])
        if not user:
            continue
        run("UPDATE messages SET recipient_id=? WHERE id=?", user["id"], msg["id"])
        await notify(bot, user["id"], "💌 Тебе пришли добрые слова!",
                     open_button("message", msg["id"]))
        if not WEBAPP_URL:
            await notify(bot, user["id"], msg["text"])


def extract(message):
    """Возвращает (тип, текст, file_id) или None, если формат не подходит."""
    caption = message.caption or ""
    if message.text:
        return "text", message.text, None
    if message.photo:
        return "photo", caption, message.photo[-1].file_id
    if message.animation:
        return "animation", caption, message.animation.file_id
    if message.video:
        return "video", caption, message.video.file_id
    if message.document:
        is_image = (message.document.mime_type or "").startswith("image/")
        return "photo" if is_image else "document", caption, message.document.file_id
    if message.voice:
        return "voice", caption, message.voice.file_id
    if message.audio:
        return "audio", caption, message.audio.file_id
    return None


@router.message(Command("ban", "unban"), F.from_user.id == ADMIN_ID)
async def ban(message: Message, command: CommandObject):
    arg = (command.args or "").strip()
    if not arg.isdecimal() or int(arg) == ADMIN_ID:
        await message.answer("Напиши так: /ban 123456789 (или /unban 123456789)")
        return
    target, banned = int(arg), int(command.command == "ban")
    run("INSERT INTO users(id,banned) VALUES(?,?) "
        "ON CONFLICT(id) DO UPDATE SET banned=excluded.banned, state=NULL", target, banned)
    if banned:  # скрываем всё от этого человека и освобождаем взятые им желания
        run("UPDATE wishes SET approved=-1 WHERE author_id=?", target)
        run("UPDATE gifts SET approved=-1 WHERE sender_id=?", target)
        run("UPDATE messages SET approved=-1 WHERE sender_id=?", target)
        run("UPDATE wishes SET santa_id=NULL WHERE santa_id=? AND done=0", target)
    await message.answer(f"{'Забанен' if banned else 'Разбанен'}: {who(target)}")


@router.message(CommandStart())
async def start(message: Message):
    set_state(message.from_user.id, None)
    await message.answer(
        "🎅 Йо-хо-хо! Слышишь смех за окном? Это Санта спешит к тебе!\n"
        "В этом году ты хорошо себя вёл, а значит, тебя ждёт особенный подарок 🎁\n\n"
        "Загадай желание, стань для кого-то тайным Сантой или поделись "
        "новогодним настроением с другими ✨\n\n"
        "Чтобы всем было безопасно, создатель бота видит отправителей.",
        reply_markup=MENU)


@router.message(Command("cancel"))
@router.message(F.text == BTN_SKIP)
async def cancel(message: Message):
    set_state(message.from_user.id, None)
    run("UPDATE wishes SET santa_id=NULL WHERE santa_id=? AND done=0", message.from_user.id)
    await message.answer("Отменено.", reply_markup=MENU)


@router.message(F.text == BTN_WISH)
async def ask_wish(message: Message):
    set_state(message.from_user.id, "wish")
    await message.answer("Напиши, что тебе хотелось бы получить. Например: «нарисуй кота в шарфе».")


@router.message(F.text == BTN_SANTA)
async def santa(message: Message, bot: Bot):
    if not await give_task(bot, message.from_user.id):
        await message.answer("Свободных желаний пока нет. Загляни позже ❄️")


@router.message(F.text == BTN_KIND)
async def ask_words(message: Message):
    set_state(message.from_user.id, "words")
    await message.answer("Напиши добрые слова незнакомому человеку (до 1000 символов).")


@router.message()
async def content(message: Message, bot: Bot):
    user_id = message.from_user.id
    user = one("SELECT state FROM users WHERE id=?", user_id)
    state = user["state"] if user else None
    data = extract(message)
    if not state or not data:
        await message.answer("Выбери действие на клавиатуре 👇", reply_markup=MENU)
        return
    content_type, text, file_id = data

    if state in ("wish", "words"):
        if content_type != "text" or len(text) > 1000:
            await message.answer("Здесь нужен текст до 1000 символов.")
            return
        set_state(user_id, None)
        if state == "wish":
            run("INSERT INTO wishes(author_id,wish_text) VALUES(?,?)", user_id, text)
            await message.answer("Желание принято ✨")
            if not await give_task(bot, user_id):
                await message.answer("Ответных желаний пока нет. Нажми «Стать Сантой» позже.")
        else:
            run("INSERT INTO messages(sender_id,text) VALUES(?,?)", user_id, text)
            await message.answer("Отправлено 💌 Ответные слова придут, как только найдётся пара.")
            await match_words(bot)
        return

    wish = one("SELECT * FROM wishes WHERE santa_id=? AND done=0 AND approved=1", user_id)
    set_state(user_id, None)
    if not wish:
        await message.answer("Это желание уже закрыто.", reply_markup=MENU)
        return
    await deliver_gift(bot, wish, user_id, content_type, text, file_id, message)
    await message.answer("Подарок доставлен анонимно 🎄", reply_markup=MENU)


# ---------- сервер мини-приложения ----------

def check_init_data(init_data):
    """Проверяет подпись Telegram и возвращает id пользователя."""
    try:
        data = dict(parse_qsl(init_data, keep_blank_values=True))
        received = data.pop("hash")
        check = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
        secret = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
        expected = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected.encode(), received.encode()):
            raise ValueError
        if time.time() - int(data["auth_date"]) > 86400:
            raise ValueError
        return int(json.loads(data["user"])["id"])
    except Exception:
        raise web.HTTPUnauthorized()


async def read_user(request, admin=False):
    try:
        body = await request.json()
        user_id = check_init_data(body.get("initData", ""))
    except (ValueError, AttributeError):
        raise web.HTTPBadRequest()
    if is_banned(user_id):
        raise web.HTTPForbidden()
    if admin and user_id != ADMIN_ID:
        raise web.HTTPForbidden()
    return user_id, body


async def index(request):
    page = find_page()
    if not page:
        files = ", ".join(sorted(p.name for p in ROOT.iterdir()))
        raise web.HTTPNotFound(text=f"{VERSION}: нет index.html. Есть только: {files}")
    response = web.Response(text=page.read_text(encoding="utf-8"), content_type="text/html",
                            headers={"Cache-Control": "no-cache"})
    response.enable_compression()  # картинки внутри страницы тяжёлые
    return response


async def surprise(request):
    user_id, body = await read_user(request)
    tables = {"gift": "gifts", "message": "messages"}
    wanted, item_id = body.get("type"), body.get("deliveryId")
    row, kind = None, None
    for name, table in tables.items():
        if wanted == name and item_id:
            row = one(f"SELECT * FROM {table} WHERE id=? AND recipient_id=? AND approved=1",
                      item_id, user_id)
            kind = name
    if not row:
        for name, table in tables.items():
            row = one(f"SELECT * FROM {table} WHERE recipient_id=? AND seen=0 AND approved=1 "
                      "ORDER BY id LIMIT 1", user_id)
            if row:
                kind = name
                break
    item = None
    if row:
        run(f"UPDATE {tables[kind]} SET seen=1 WHERE id=?", row["id"])
        media = {"photo": "photo", "video": "video", "animation": "video"}
        item = {"id": row["id"], "kind": kind, "text": row["text"] or "",
                "mediaKind": media.get(row["content_type"]),
                "hasChatMedia": bool(row["file_id"]), "thanked": bool(row["thanked"])}
    return web.json_response({"isAdmin": user_id == ADMIN_ID, "item": item})


async def send_file(request, row):
    if not row or not row["file_id"]:
        raise web.HTTPNotFound()
    try:
        buffer = await request.app["bot"].download(row["file_id"])
    except Exception:  # Telegram не отдаёт файлы больше 20 МБ
        raise web.HTTPNotFound()
    mime = {"photo": "image/jpeg", "video": "video/mp4", "animation": "video/mp4"}
    return web.Response(body=buffer.read(),
                        content_type=mime.get(row["content_type"], "application/octet-stream"))


async def media(request):
    user_id = check_init_data(request.headers.get("X-Init-Data", ""))
    row = one("SELECT * FROM gifts WHERE id=? AND recipient_id=? AND approved=1",
              int(request.match_info["id"]), user_id)
    return await send_file(request, row)


async def admin_media(request):
    if check_init_data(request.headers.get("X-Init-Data", "")) != ADMIN_ID:
        raise web.HTTPForbidden()
    table = {"gift": "gifts", "message": "messages"}.get(request.match_info["entity"])
    if not table:
        raise web.HTTPNotFound()
    row = one(f"SELECT * FROM {table} WHERE id=?", int(request.match_info["id"]))
    return await send_file(request, row)


async def thank(request):
    user_id, body = await read_user(request)
    table = {"gift": "gifts", "message": "messages"}.get(body.get("kind"))
    note = str(body.get("note", "")).strip()[:240]
    if not table or not note:
        raise web.HTTPBadRequest()
    row = one(f"SELECT * FROM {table} WHERE id=? AND recipient_id=? AND thanked=0 AND approved=1",
              body.get("itemId"), user_id)
    if not row:
        raise web.HTTPNotFound()
    run(f"UPDATE {table} SET thanked=1 WHERE id=?", row["id"])
    await notify(request.app["bot"], row["sender_id"], f"💛 Тебе анонимное спасибо:\n\n{note}")
    return web.json_response({"ok": True})


async def admin_state(request):
    await read_user(request, admin=True)

    def items(table):
        rows = db.execute(f"SELECT * FROM {table} ORDER BY id DESC LIMIT 50").fetchall()
        return [{"id": r["id"], "content_type": r["content_type"], "approved": r["approved"],
                 "text": f"От: {who(r['sender_id'])} | {r['text'] or 'без текста'}",
                 "has_media": bool(r["file_id"]),
                 "has_preview": r["content_type"] in ("photo", "video", "animation")}
                for r in rows]

    wishes = db.execute("SELECT id,author_id,wish_text FROM wishes "
                        "WHERE done=0 AND approved=1 ORDER BY id").fetchall()
    return web.json_response({"unfulfilled_wishes": [
                                  {**dict(w), "author_id": who(w["author_id"])} for w in wishes],
                              "messages": items("messages"), "gifts": items("gifts")})


async def admin_send_gift(request):
    user_id, body = await read_user(request, admin=True)
    text = str(body.get("giftText", "")).strip()[:1000]
    wish = one("SELECT * FROM wishes WHERE id=? AND done=0 AND approved=1", body.get("wishId"))
    if not wish or not text:
        raise web.HTTPNotFound()
    bot = request.app["bot"]
    await deliver_gift(bot, wish, user_id, "text", text, None)
    if wish["santa_id"] and wish["santa_id"] != user_id:
        await notify(bot, wish["santa_id"], "Это желание уже исполнил создатель бота 🎄")
    return web.json_response({"ok": True})


async def admin_moderate(request):
    _, body = await read_user(request, admin=True)
    table = {"wish": "wishes", "gift": "gifts", "message": "messages"}.get(body.get("entity"))
    value = {"approve": 1, "reject": -1}.get(body.get("action"))
    if not table or value is None:
        raise web.HTTPBadRequest()
    run(f"UPDATE {table} SET approved=? WHERE id=?", value, body.get("entityId"))
    return web.json_response({"ok": True})


def make_app(bot):
    app = web.Application()
    app["bot"] = bot
    app.add_routes([
        web.get("/", index),
        web.post("/api/surprise", surprise),
        web.get(r"/api/media/{id:\d+}", media),
        web.post("/api/thank-santa", thank),
        web.post("/api/admin/state", admin_state),
        web.post("/api/admin/send-gift", admin_send_gift),
        web.post("/api/admin/moderate", admin_moderate),
        web.get(r"/api/admin/media/{entity}/{id:\d+}", admin_media),
    ])
    return app


async def main():
    if not BOT_TOKEN:
        raise SystemExit("Не задана переменная BOT_TOKEN")
    logging.info("Запуск: %s, страница: %s", VERSION, find_page())
    bot = Bot(BOT_TOKEN)
    dp = Dispatcher()
    router.message.filter(F.chat.type == "private")
    router.message.outer_middleware(guard)
    dp.include_router(router)
    runner = web.AppRunner(make_app(bot))
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", PORT).start()
    try:
        await bot.delete_webhook()
        if WEBAPP_URL:  # постоянная кнопка мини-приложения рядом с полем ввода
            await bot.set_chat_menu_button(menu_button=MenuButtonWebApp(
                text="Почта 🎄", web_app=WebAppInfo(url=WEBAPP_URL + "/")))
        await dp.start_polling(bot)
    finally:
        await runner.cleanup()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
