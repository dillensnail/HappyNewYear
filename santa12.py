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
from aiogram.types import (BufferedInputFile, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton,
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
VERSION = "версия 12"
BTN_ABOUT = "❓ Что это за бот"
BTN_SEND = "📤 Всё верно, отправить"
BTN_REDO = "🗑 Собрать заново"
IDEAS = ("🎨 арт или рисунок\n🧩 мудборд\n✂️ коллаж\n📷 фото\n🎬 видео")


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
BTN_DONE = "✅ Отправить подарок"
MAX_PARTS = 10
MAX_FILE = 20 * 1024 * 1024  # больше Telegram не даст боту скачать
REVIEW_SECONDS = 24 * 3600
TABLES = {"wish": "wishes", "gift": "gifts", "message": "messages"}
SENDERS = {"wish": "author_id", "gift": "sender_id", "message": "sender_id"}
MEDIA = ("photo", "video", "animation", "audio", "voice", "document")
MENU = ReplyKeyboardMarkup(
    keyboard=[[KeyboardButton(text=BTN_WISH), KeyboardButton(text=BTN_SANTA)],
              [KeyboardButton(text=BTN_KIND)],
              [KeyboardButton(text=BTN_ABOUT), KeyboardButton(text=BTN_SKIP)]],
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
db.executescript("""
CREATE TABLE IF NOT EXISTS parts(id INTEGER PRIMARY KEY, gift_id INTEGER, draft_user INTEGER,
  kind TEXT, file_id TEXT, text TEXT);
CREATE TABLE IF NOT EXISTS videos(id INTEGER PRIMARY KEY, kind TEXT, file_id TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
""")
for table, column in (("users", "username TEXT"), ("users", "banned INTEGER DEFAULT 0"),
                      ("wishes", "created REAL"), ("gifts", "created REAL"),
                      ("messages", "created REAL")):
    try:
        db.execute(f"ALTER TABLE {table} ADD COLUMN {column}")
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
    wish = take_wish(user_id)
    if not wish:
        return False
    set_state(user_id, "gift")
    run("DELETE FROM parts WHERE draft_user=?", user_id)
    keyboard = ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text=BTN_DONE)],
                                             [KeyboardButton(text=BTN_SKIP)]], resize_keyboard=True)
    await notify(bot, user_id,
                 f"🎅 Тебе выпало желание:\n\n{wish['wish_text']}\n\n"
                 f"Присылай всё, что хочешь подарить (до {MAX_PARTS} вложений): текст, фото, видео, "
                 f"аудио, голосовые. Когда закончишь, нажми «{BTN_DONE}».\n"
                 "Или собери подарок в приложении «Почта».", keyboard)
    return True


def gift_parts(gift):
    rows = db.execute("SELECT * FROM parts WHERE gift_id=? ORDER BY id", (gift["id"],)).fetchall()
    if rows:
        return [dict(r) for r in rows]
    if gift["file_id"]:  # подарки, отправленные до обновления
        return [{"id": 0, "kind": gift["content_type"], "file_id": gift["file_id"], "text": ""}]
    return []


async def send_part(bot, chat_id, kind, file_id):
    return await getattr(bot, f"send_{kind}")(chat_id, file_id)


async def review(bot, kind, item_id):
    """Присылает создателю превью с кнопками."""
    row = one(f"SELECT * FROM {TABLES[kind]} WHERE id=?", item_id)
    title = {"wish": "Желание", "gift": "Подарок", "message": "Добрые слова"}[kind]
    text = row["wish_text"] if kind == "wish" else row["text"]
    try:
        await bot.send_message(ADMIN_ID, f"🔎 {title} #{item_id}\nОт: {who(row[SENDERS[kind]])}"
                                         f"\n\n{text or '(без текста)'}"[:4000])
        if kind == "gift":
            for part in gift_parts(row):
                await send_part(bot, ADMIN_ID, part["kind"], part["file_id"])
        buttons = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="✅ Одобрить", callback_data=f"m:ok:{kind}:{item_id}"),
            InlineKeyboardButton(text="↩️ Вернуть", callback_data=f"m:no:{kind}:{item_id}")]])
        await bot.send_message(ADMIN_ID, f"{title} #{item_id}: решить? Без ответа пройдёт через 24 часа.",
                               reply_markup=buttons)
    except Exception:
        logging.exception("Не удалось отправить на проверку")


async def publish(bot, kind, item_id):
    """Одобряет запись и доставляет получателю."""
    row = one(f"SELECT * FROM {TABLES[kind]} WHERE id=?", item_id)
    if not row or row["approved"] == 1 or is_banned(row[SENDERS[kind]]):
        return False
    run(f"UPDATE {TABLES[kind]} SET approved=1 WHERE id=?", item_id)
    if kind == "wish":
        await notify(bot, row["author_id"], "✨ Твоё желание принято и ждёт Санту!")
    elif kind == "message":
        if row["recipient_id"] is None:
            await match_words(bot)
    else:
        run("UPDATE wishes SET done=1 WHERE id=?", row["wish_id"])
        await notify(bot, row["recipient_id"], "🎁 Тебе пришёл подарок от тайного Санты!",
                     open_button("gift", item_id))
        if not WEBAPP_URL:
            for part in gift_parts(row):
                await send_part(bot, row["recipient_id"], part["kind"], part["file_id"])
            if row["text"]:
                await notify(bot, row["recipient_id"], row["text"])
    return True


async def reject(bot, kind, item_id):
    """Возвращает запись отправителю."""
    row = one(f"SELECT * FROM {TABLES[kind]} WHERE id=?", item_id)
    if not row or row["approved"] == -1:
        return False
    run(f"UPDATE {TABLES[kind]} SET approved=-1 WHERE id=?", item_id)
    if kind == "gift":
        run("UPDATE wishes SET done=0 WHERE id=?", row["wish_id"])
    what = {"wish": "желание", "gift": "подарок", "message": "послание"}[kind]
    hint = " Нажми «Стать Сантой», чтобы отправить заново." if kind == "gift" else ""
    await notify(bot, row[SENDERS[kind]], f"↩️ Твоё {what} вернули после проверки.{hint}")
    return True


async def submit(bot, kind, item_id):
    row = one(f"SELECT * FROM {TABLES[kind]} WHERE id=?", item_id)
    if row[SENDERS[kind]] == ADMIN_ID:
        await publish(bot, kind, item_id)
    else:
        await review(bot, kind, item_id)


async def auto_approve(bot):
    while True:
        for kind, table in TABLES.items():
            rows = db.execute(f"SELECT id FROM {table} WHERE approved=0 AND created<?",
                              (time.time() - REVIEW_SECONDS,)).fetchall()
            for row in rows:
                try:
                    await publish(bot, kind, row["id"])
                except Exception:
                    logging.exception("Автоодобрение не удалось")
        await asyncio.sleep(300)


def current_wish(user_id):
    """Желание, по которому этот Санта ещё не отправил подарок."""
    return one("SELECT * FROM wishes WHERE santa_id=? AND done=0 AND approved=1 AND id NOT IN "
               "(SELECT wish_id FROM gifts WHERE approved=0)", user_id)


def take_wish(user_id):
    wish = current_wish(user_id)
    if not wish:
        wish = one("SELECT * FROM wishes WHERE santa_id IS NULL AND done=0 AND approved=1 "
                   "AND author_id!=? ORDER BY id LIMIT 1", user_id)
        if wish:
            run("UPDATE wishes SET santa_id=? WHERE id=?", user_id, wish["id"])
    return wish


async def create_gift(bot, wish, sender_id, text, parts):
    content_type = parts[0][0] if parts else "text"
    file_id = parts[0][1] if parts else None
    gift_id = run(
        "INSERT INTO gifts(wish_id,sender_id,recipient_id,content_type,text,file_id,approved,created) "
        "VALUES(?,?,?,?,?,?,0,?)", wish["id"], sender_id, wish["author_id"], content_type,
        text, file_id, time.time()).lastrowid
    for kind, part_file, part_text in parts:
        run("INSERT INTO parts(gift_id,kind,file_id,text) VALUES(?,?,?,?)",
            gift_id, kind, part_file, part_text)
    await submit(bot, "gift", gift_id)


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


async def send_greeting(message, text):
    """Приветствие со случайным видео создателя, если они добавлены."""
    video = one("SELECT * FROM videos ORDER BY RANDOM() LIMIT 1")
    try:
        if video and video["kind"] == "video_note":  # у кружков не бывает подписи
            await message.answer_video_note(video["file_id"])
        elif video:
            send = message.answer_animation if video["kind"] == "animation" else message.answer_video
            await send(video["file_id"], caption=text, reply_markup=MENU)
            return
    except Exception:
        logging.exception("Не удалось отправить видео приветствия")
    await message.answer(text, reply_markup=MENU)


@router.message(CommandStart())
async def start(message: Message):
    set_state(message.from_user.id, None)
    await send_greeting(message, (
        "🎅 Йо-хо-хо! Слышишь смех за окном? Это Санта спешит к тебе!\n"
        "В этом году ты хорошо себя вёл, а значит, тебя ждёт особенный подарок 🎁\n\n"
        "Загадай желание, стань для кого-то тайным Сантой или поделись "
        "новогодним настроением с другими ✨"))


@router.message(Command("cancel"))
@router.message(F.text == BTN_SKIP)
async def cancel(message: Message):
    set_state(message.from_user.id, None)
    run("DELETE FROM parts WHERE draft_user=?", message.from_user.id)
    run("UPDATE wishes SET santa_id=NULL WHERE santa_id=? AND done=0 AND id NOT IN "
        "(SELECT wish_id FROM gifts WHERE approved=0)", message.from_user.id)
    await message.answer("Отменено.", reply_markup=MENU)


@router.message(F.text == BTN_WISH)
async def ask_wish(message: Message):
    set_state(message.from_user.id, "wish")
    await message.answer(
        "Привет! Готов загадать своё желание Санте? Что такое, не знаешь, что загадать? "
        "Давай подскажу!\n\n"
        "В этом году Санта наготовил кучу виртуальных подарков для тебя, поэтому проси что угодно. "
        "Например:\n"
        "<blockquote>• арт или рисунок\n• мудборд\n• коллаж\n• фото\n• видео\n• музыку\n"
        "• и иные подарки</blockquote>\n"
        "Напиши своё желание. Например: «мудборд в зимнем стиле» или «арт с котом в шарфе». "
        "И твой Санта обязательно пришлёт тебе что-нибудь!", parse_mode="HTML")


@router.message(F.text == BTN_SANTA)
async def santa(message: Message, bot: Bot):
    if not await give_task(bot, message.from_user.id):
        await message.answer("Свободных желаний пока нет. Загляни позже ❄️")


@router.message(F.text == BTN_KIND)
async def ask_words(message: Message):
    set_state(message.from_user.id, "words")
    await message.answer("Напиши добрые слова незнакомому человеку, а он напишет тебе! "
                         "Подари частичку новогоднего настроения другому 🎅❤️")


@router.message(Command("music"), F.from_user.id == ADMIN_ID)
async def ask_music(message: Message):
    set_state(message.from_user.id, "music")
    await message.answer("Пришли аудиофайл с песней (до 20 МБ). /nomusic отключит музыку.")


@router.message(Command("nomusic"), F.from_user.id == ADMIN_ID)
async def no_music(message: Message):
    run("DELETE FROM settings WHERE key='music'")
    await message.answer("Музыка отключена.")


@router.message(Command("video"), F.from_user.id == ADMIN_ID)
async def ask_video(message: Message):
    set_state(message.from_user.id, "video")
    await message.answer("Присылай видео для приветствия по одному или сразу несколько (можно гифки и кружки). "
                         "Когда закончишь, нажми /ready. Удалить все: /novideo")


@router.message(Command("ready"), F.from_user.id == ADMIN_ID)
async def video_ready(message: Message):
    set_state(message.from_user.id, None)
    count = one("SELECT COUNT(*) AS n FROM videos")["n"]
    await message.answer(f"Готово! Видео в приветствии: {count}. Проверь: /start", reply_markup=MENU)


@router.message(Command("novideo"), F.from_user.id == ADMIN_ID)
async def no_video(message: Message):
    run("DELETE FROM videos")
    await message.answer("Все видео из приветствия убраны.")


async def adding_video(message: Message):
    # обязательно async: обычную функцию aiogram запускает в другом потоке, а SQLite этого не терпит
    user = one("SELECT state FROM users WHERE id=?", ADMIN_ID)
    return bool(user and user["state"] == "video")


@router.message(F.from_user.id == ADMIN_ID, F.video | F.animation | F.video_note,
                adding_video)
async def add_video(message: Message):
    for kind in ("video_note", "animation", "video"):
        media = getattr(message, kind)
        if media:
            run("INSERT OR IGNORE INTO videos(kind,file_id) VALUES(?,?)", kind, media.file_id)
            break
    if not message.media_group_id:
        await message.answer("Добавила ✅ Ещё или /ready")


@router.message(F.text == BTN_ABOUT)
async def about(message: Message):
    set_state(message.from_user.id, None)
    await message.answer(
        "🎄 <b>Что это за бот</b>\n\n"
        "Это тайный Санта с виртуальными подарками. Ты радуешь незнакомого человека, "
        "а кто-то радует тебя.\n\n"
        "<b>Что можно делать</b>\n"
        "🎁 Загадать желание\n"
        "🎅 Стать Сантой и исполнить чужое\n"
        "💌 Обменяться добрыми словами\n"
        "📬 Открывать подарки в приложении «Почта» и говорить анонимное спасибо\n\n"
        "<b>Правила</b>\n"
        "<blockquote>• никакого 18+ и жестокости\n• без оскорблений и угроз\n"
        "• не присылай чужие фото и личные данные\n• без рекламы и ссылок\n"
        "• взял желание — постарайся исполнить</blockquote>\n"
        "<b>Нюансы</b>\n"
        "• подарки и слова проходят проверку, это занимает до 24 часов\n"
        "• для получателя ты аноним, но создатель бота видит отправителей и может заблокировать нарушителя\n"
        "• отменить действие: «↩️ Отмена»",
        parse_mode="HTML", reply_markup=MENU)


@router.message(F.text == BTN_DONE)
async def preview(message: Message, bot: Bot):
    user_id = message.from_user.id
    rows = db.execute("SELECT * FROM parts WHERE draft_user=? ORDER BY id", (user_id,)).fetchall()
    if not current_wish(user_id) or not rows:
        await message.answer("Сначала возьми желание и пришли хотя бы что-нибудь 🎁")
        return
    await message.answer("👀 Вот что получит человек:")
    for row in rows:
        if row["file_id"]:
            await send_part(bot, user_id, row["kind"], row["file_id"])
    text = "\n".join(r["text"] for r in rows if r["text"])[:1000]
    if text:
        await message.answer(text)
    keyboard = ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text=BTN_SEND)],
                                             [KeyboardButton(text=BTN_REDO), KeyboardButton(text=BTN_SKIP)]],
                                   resize_keyboard=True)
    await message.answer("Отправляем? Можно ещё что-то добавить или собрать заново.", reply_markup=keyboard)


@router.message(F.text == BTN_REDO)
async def redo(message: Message, bot: Bot):
    run("DELETE FROM parts WHERE draft_user=?", message.from_user.id)
    if not await give_task(bot, message.from_user.id):
        await message.answer("Это желание уже закрыто.", reply_markup=MENU)


@router.message(F.text == BTN_SEND)
async def done(message: Message, bot: Bot):
    user_id = message.from_user.id
    wish = current_wish(user_id)
    rows = db.execute("SELECT * FROM parts WHERE draft_user=? ORDER BY id", (user_id,)).fetchall()
    if not wish or not rows:
        await message.answer("Сначала возьми желание и пришли хотя бы что-нибудь 🎁")
        return
    set_state(user_id, None)
    run("DELETE FROM parts WHERE draft_user=?", user_id)
    text = "\n".join(r["text"] for r in rows if r["text"])[:1000]
    parts = [(r["kind"], r["file_id"], "") for r in rows if r["file_id"]]
    await create_gift(bot, wish, user_id, text, parts)
    await message.answer("Подарок упакован 🎄 Он придёт после проверки, не позже чем через сутки.",
                         reply_markup=MENU)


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

    if state == "music" and user_id == ADMIN_ID:
        if not message.audio or (message.audio.file_size or 0) > MAX_FILE:
            await message.answer("Нужен именно аудиофайл (музыка) до 20 МБ.")
            return
        run("INSERT OR REPLACE INTO settings(key,value) VALUES('music',?)", file_id)
        set_state(user_id, None)
        await message.answer("Песня подключена 🎶 Открой приложение заново.", reply_markup=MENU)
        return

    if state in ("wish", "words"):
        if content_type != "text" or len(text) > 1000:
            await message.answer("Здесь нужен текст до 1000 символов.")
            return
        set_state(user_id, None)
        if state == "wish":
            item_id = run("INSERT INTO wishes(author_id,wish_text,approved,created) VALUES(?,?,0,?)",
                          user_id, text, time.time()).lastrowid
            await message.answer("Желание отправлено на проверку ✨")
            await submit(bot, "wish", item_id)
            if not await give_task(bot, user_id):
                await message.answer("Ответных желаний пока нет. Нажми «Стать Сантой» позже.")
        else:
            item_id = run("INSERT INTO messages(sender_id,text,approved,created) VALUES(?,?,0,?)",
                          user_id, text, time.time()).lastrowid
            await message.answer("Отправлено 💌 Слова дойдут после проверки.")
            await submit(bot, "message", item_id)
        return

    if state != "gift" or not current_wish(user_id):
        set_state(user_id, None)
        await message.answer("Это желание уже закрыто.", reply_markup=MENU)
        return
    count = one("SELECT COUNT(*) AS n FROM parts WHERE draft_user=?", user_id)["n"]
    if count >= MAX_PARTS:
        await message.answer(f"Уже {MAX_PARTS} вложений, нажми «{BTN_DONE}».")
        return
    if content_type == "text":
        file_id, text = None, text
    run("INSERT INTO parts(draft_user,kind,file_id,text) VALUES(?,?,?,?)",
        user_id, content_type, file_id, text)
    if not message.media_group_id:  # на альбом не отвечаем десять раз
        await message.answer(f"Добавила ({count + 1}). Ещё что-то или «{BTN_DONE}»?")


@router.callback_query(F.data.startswith("m:"), F.from_user.id == ADMIN_ID)
async def decide(call: CallbackQuery, bot: Bot):
    _, action, kind, item_id = call.data.split(":")
    changed = await (publish if action == "ok" else reject)(bot, kind, int(item_id))
    result = ("Одобрено ✅" if action == "ok" else "Возвращено ↩️") if changed else "Уже решено"
    await call.answer(result)
    try:
        await call.message.edit_text(f"#{item_id}: {result}")
    except Exception:
        pass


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


EXTRA = r"""
<style>
#previewMedia>*{display:block;max-width:100%;max-height:300px;width:auto;margin:8px auto;border-radius:8px}
#previewMedia audio{width:100%}
#extra .card audio,#mediaBox audio{width:100%;margin-top:10px}
#mediaBox .frame{margin-bottom:8px}
#musicBtn{position:fixed;left:10px;top:10px;z-index:19;width:44px;height:44px;padding:0}
#stateCard{padding-top:10vh}
#stateCard p{margin:18px 0}
#extra>div.center{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:14px 0}
#extra>div.center button{width:100%}
#giftForm .center{display:flex;flex-direction:column;gap:8px}
</style>
<div class="wrap" id="extra">
 <div class="center">
  <button id="santaBtn">🎅 Сделать подарок</button>
  <button id="inboxBtn">📬 Мои подарки</button>
 </div>
 <div class="card" id="giftForm" hidden>
  <p id="wishText"></p>
  <textarea id="giftText" rows="3" maxlength="1000" placeholder="Слова к подарку..."></textarea>
  <input id="giftFiles" type="file" multiple accept="image/*,video/*,audio/*">
  <small>До 10 файлов, каждый до 20 МБ</small>
  <div id="preview" hidden><h2 style="color:var(--berry)">Так увидит человек</h2><div id="previewMedia"></div><p id="previewText" style="white-space:pre-wrap;overflow-wrap:anywhere"></p></div>
  <div class="center"><button id="previewBtn">👀 Предпросмотр</button><button id="giftSend" hidden>Отправить подарок</button></div>
 </div>
 <div id="inboxList"></div>
</div>
<button id="musicBtn" hidden>🎵</button>
<script>
(()=>{
const headers={"X-Init-Data":initData};
const say=t=>{try{tg.showAlert(t)}catch{alert(t)}};
const json=async url=>{const r=await post(url,{});if(!r.ok)throw 0;return r.json()};
let round=0;
loadMedia=async function(item){
 const box=$("mediaBox"),mine=++round;box.replaceChildren();
 for(const part of item.parts||[]){
  try{
   const res=await fetch(`/api/media/${item.id}/${part.id}`,{headers});
   if(!res.ok)throw 0;
   const url=URL.createObjectURL(await res.blob());
   if(mine!==round)return;
   let node;
   if(part.kind==="audio"||part.kind==="voice")node=el("audio",{controls:true,src:url});
   else if(part.kind==="document")node=el("a",{href:url,download:"podarok",textContent:"📎 Скачать файл"});
   else{
    const video=part.kind!=="photo",m=el(video?"video":"img",{className:"art",src:url});
    if(video){m.playsInline=true;if(part.kind==="animation")m.autoplay=m.loop=m.muted=true;else m.controls=true}
    if(part.kind!=="video")m.onclick=()=>openLightbox(m);
    node=el("div",{className:"frame"},m);
   }
   box.append(node);
  }catch{if(mine===round)box.append(el("p",{textContent:"Одно вложение не загрузилось (возможно, больше 20 МБ)."}))}
 }
};
$("santaBtn").onclick=async()=>{
 try{const {wish}=await json("/api/task");
  if(!wish)return say("Свободных желаний пока нет ❄️");
  $("wishText").textContent="Тебе выпало желание: "+wish.text;$("giftForm").hidden=false;$("giftForm").scrollIntoView({behavior:"smooth"});
 }catch{say("Не получилось, попробуй ещё раз.")}
};
let urls=[];
function dropPreview(){urls.forEach(URL.revokeObjectURL);urls=[];$("previewMedia").replaceChildren();$("preview").hidden=true;$("giftSend").hidden=true}
$("giftText").oninput=$("giftFiles").onchange=dropPreview;
$("previewBtn").onclick=()=>{
 dropPreview();
 const text=$("giftText").value.trim(),files=[...$("giftFiles").files];
 if(!text&&!files.length)return say("Добавь слова или файл");
 if(files.length>10||files.some(f=>f.size>20*1024*1024))return say("Не больше 10 файлов по 20 МБ");
 for(const f of files){
  const src=URL.createObjectURL(f);urls.push(src);
  const t=f.type.split("/")[0];
  $("previewMedia").append(t==="image"?el("img",{src}):t==="video"?el("video",{src,controls:true,playsInline:true}):t==="audio"?el("audio",{src,controls:true}):el("p",{textContent:"📎 "+f.name}));
 }
 $("previewText").textContent=text;$("preview").hidden=false;$("giftSend").hidden=false;
};
$("giftSend").onclick=async()=>{
 const text=$("giftText").value.trim(),files=[...$("giftFiles").files],btn=$("giftSend");
 if(!text&&!files.length)return say("Добавь слова или файл");
 if(files.length>10||files.some(f=>f.size>20*1024*1024))return say("Не больше 10 файлов по 20 МБ");
 const form=new FormData();form.append("text",text);files.forEach(f=>form.append("files",f));
 btn.disabled=true;btn.textContent="Отправляю...";
 try{const r=await fetch("/api/send-gift",{method:"POST",headers,body:form});if(!r.ok)throw 0;
  $("giftText").value="";$("giftFiles").value="";dropPreview();$("giftForm").hidden=true;say("Подарок упакован! Придёт после проверки 🎄");
 }catch{say("Не получилось отправить. Возможно, желание уже закрыто.")}
 finally{btn.disabled=false;btn.textContent="Отправить подарок"}
};
$("inboxBtn").onclick=async()=>{
 try{const {items}=await json("/api/inbox");
  $("inboxList").replaceChildren(...(items.length?items.map(i=>el("div",{className:"card"},
   button((i.kind==="gift"?"🎁 Подарок":"💌 Письмо")+" #"+i.id,"",()=>{prepare(i);scrollTo(0,0)}))):[el("div",{className:"card",textContent:"Пока пусто."})]));
 }catch{say("Не получилось загрузить.")}
};
document.querySelectorAll(".tabs button").forEach(b=>b.addEventListener("click",()=>$("extra").hidden=b.dataset.tab!=="userTab"));
if(initData)json("/api/inbox").then(async d=>{
 if(!d.music)return;
 const res=await fetch("/api/music",{headers});if(!res.ok)return;
 const song=new Audio(URL.createObjectURL(await res.blob()));song.loop=true;song.volume=.5;
 const b=$("musicBtn");b.hidden=false;
 // если на странице уже есть свой значок звука, оставляем только этот
 document.querySelectorAll("button").forEach(x=>{if(x!==b&&/^[🔇🔈🔉🔊🎵]\uFE0F?$/u.test(x.textContent.trim()))x.style.display="none"});let off=false;
 const show=()=>b.textContent=song.paused?"🔇":"🎵";show();
 song.onplay=song.onpause=show;
 b.onclick=e=>{e.stopPropagation();off=!song.paused;off?song.pause():song.play()};
 document.addEventListener("click",()=>{if(!off&&song.paused)song.play().catch(()=>{})});
 song.play().catch(()=>{});
}).catch(()=>{});
})();
</script>
"""


async def index(request):
    page = find_page()
    if not page:
        files = ", ".join(sorted(p.name for p in ROOT.iterdir()))
        raise web.HTTPNotFound(text=f"{VERSION}: нет index.html. Есть только: {files}")
    html = page.read_text(encoding="utf-8")
    head, sep, tail = html.rpartition("</body>")
    html = head + EXTRA + sep + tail if sep else html + EXTRA
    response = web.Response(text=html, content_type="text/html", headers={"Cache-Control": "no-cache"})
    response.enable_compression()
    return response


def item_json(kind, row):
    if kind == "gift":
        parts = [{"id": p["id"], "kind": p["kind"]} for p in gift_parts(row) if p["file_id"]]
    else:
        parts = []
    return {"id": row["id"], "kind": kind, "text": row["text"] or "", "parts": parts,
            "mediaKind": None, "hasChatMedia": False, "thanked": bool(row["thanked"])}


async def surprise(request):
    user_id, body = await read_user(request)
    tables = {"gift": "gifts", "message": "messages"}
    wanted, item_id = body.get("type"), body.get("deliveryId")
    found = None
    if wanted in tables and item_id:
        row = one(f"SELECT * FROM {tables[wanted]} WHERE id=? AND recipient_id=? AND approved=1",
                  item_id, user_id)
        found = (wanted, row) if row else None
    if not found:
        for kind, table in tables.items():
            row = one(f"SELECT * FROM {table} WHERE recipient_id=? AND seen=0 AND approved=1 "
                      "ORDER BY id LIMIT 1", user_id)
            if row:
                found = (kind, row)
                break
    if found:
        run(f"UPDATE {tables[found[0]]} SET seen=1 WHERE id=?", found[1]["id"])
    return web.json_response({"isAdmin": user_id == ADMIN_ID,
                              "item": item_json(*found) if found else None})


async def inbox(request):
    user_id, _ = await read_user(request)
    items = []
    for kind, table in (("gift", "gifts"), ("message", "messages")):
        rows = db.execute(f"SELECT * FROM {table} WHERE recipient_id=? AND approved=1 "
                          "ORDER BY id DESC LIMIT 20", (user_id,)).fetchall()
        items += [item_json(kind, r) for r in rows]
    music = one("SELECT value FROM settings WHERE key='music'")
    return web.json_response({"items": items, "music": bool(music)})


async def task(request):
    user_id, _ = await read_user(request)
    wish = take_wish(user_id)
    return web.json_response({"wish": {"id": wish["id"], "text": wish["wish_text"]} if wish else None})


async def app_send_gift(request):
    """Подарок, собранный в мини-приложении: текст и файлы."""
    user_id = check_init_data(request.headers.get("X-Init-Data", ""))
    if is_banned(user_id):
        raise web.HTTPForbidden()
    wish = current_wish(user_id)
    if not wish:
        raise web.HTTPNotFound()
    bot, text, parts = request.app["bot"], "", []
    async for field in await request.multipart():
        if field.name == "text":
            text = (await field.text()).strip()[:1000]
        elif field.name == "files" and field.filename and len(parts) < MAX_PARTS:
            data = bytearray()
            while chunk := await field.read_chunk():
                data += chunk
                if len(data) > MAX_FILE:
                    raise web.HTTPRequestEntityTooLarge(max_size=MAX_FILE, actual_size=len(data))
            mime = field.headers.get("Content-Type", "")
            kind = ("animation" if mime == "image/gif" else "photo" if mime in ("image/jpeg", "image/png", "image/webp")
                    else "video" if mime == "video/mp4" else "audio" if mime.startswith("audio/") else "document")
            # файл кладётся в Telegram тихим сообщением самому отправителю, чтобы получить file_id
            sent = await getattr(bot, f"send_{kind}")(
                user_id, BufferedInputFile(bytes(data), field.filename), disable_notification=True)
            media = getattr(sent, kind, None) or sent.document
            if kind == "photo":
                media = sent.photo[-1]
            else:
                kind = kind if getattr(sent, kind, None) else "document"
            parts.append((kind, media.file_id, ""))
    if not text and not parts:
        raise web.HTTPBadRequest()
    set_state(user_id, None)
    run("DELETE FROM parts WHERE draft_user=?", user_id)
    await create_gift(bot, wish, user_id, text, parts)
    return web.json_response({"ok": True})


async def download(request, file_id, kind):
    try:
        buffer = await request.app["bot"].download(file_id)
    except Exception:
        raise web.HTTPNotFound()
    mime = {"photo": "image/jpeg", "video": "video/mp4", "animation": "video/mp4",
            "audio": "audio/mpeg", "voice": "audio/ogg"}
    return web.Response(body=buffer.read(), content_type=mime.get(kind, "application/octet-stream"))


async def media(request):
    user_id = check_init_data(request.headers.get("X-Init-Data", ""))
    gift = one("SELECT * FROM gifts WHERE id=? AND recipient_id=? AND approved=1",
               int(request.match_info["id"]), user_id)
    part_id = int(request.match_info["part"])
    for part in gift_parts(gift) if gift else []:
        if part["id"] == part_id and part["file_id"]:
            return await download(request, part["file_id"], part["kind"])
    raise web.HTTPNotFound()


async def music(request):
    check_init_data(request.headers.get("X-Init-Data", ""))
    row = one("SELECT value FROM settings WHERE key='music'")
    if not row:
        raise web.HTTPNotFound()
    return await download(request, row["value"], "audio")


async def admin_media(request):
    if check_init_data(request.headers.get("X-Init-Data", "")) != ADMIN_ID:
        raise web.HTTPForbidden()
    table = {"gift": "gifts", "message": "messages"}.get(request.match_info["entity"])
    if not table:
        raise web.HTTPNotFound()
    row = one(f"SELECT * FROM {table} WHERE id=?", int(request.match_info["id"]))
    if not row or not row["file_id"]:
        raise web.HTTPNotFound()
    return await download(request, row["file_id"], row["content_type"])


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
    if user_id != ADMIN_ID:
        await notify(request.app["bot"], ADMIN_ID,
                     f"💛 Спасибо от {who(user_id)} для {who(row['sender_id'])}:\n\n{note}")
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
    await create_gift(bot, wish, user_id, text, [])
    if wish["santa_id"] and wish["santa_id"] != user_id:
        await notify(bot, wish["santa_id"], "Это желание уже исполнил создатель бота 🎄")
    return web.json_response({"ok": True})


async def admin_moderate(request):
    _, body = await read_user(request, admin=True)
    table = {"wish": "wishes", "gift": "gifts", "message": "messages"}.get(body.get("entity"))
    value = {"approve": 1, "reject": -1}.get(body.get("action"))
    if not table or value is None:
        raise web.HTTPBadRequest()
    action = publish if value == 1 else reject
    await action(request.app["bot"], body["entity"], body.get("entityId"))
    return web.json_response({"ok": True})


def make_app(bot):
    app = web.Application(client_max_size=100 * 1024 * 1024)
    app["bot"] = bot
    app.add_routes([
        web.get("/", index),
        web.post("/api/surprise", surprise),
        web.get(r"/api/media/{id:\d+}/{part:\d+}", media),
        web.get("/api/music", music),
        web.post("/api/inbox", inbox),
        web.post("/api/task", task),
        web.post("/api/send-gift", app_send_gift),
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
    checker = asyncio.create_task(auto_approve(bot))
    try:
        await bot.delete_webhook()
        if WEBAPP_URL:  # постоянная кнопка мини-приложения рядом с полем ввода
            await bot.set_chat_menu_button(menu_button=MenuButtonWebApp(
                text="Почта 🎄", web_app=WebAppInfo(url=WEBAPP_URL + "/")))
        await dp.start_polling(bot)
    finally:
        checker.cancel()
        await runner.cleanup()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
