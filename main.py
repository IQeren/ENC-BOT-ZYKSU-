import asyncio, logging, os, io
from datetime import datetime
from aiogram import Bot, Dispatcher, F, Router
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, BufferedInputFile
from aiogram.filters import Command
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiohttp import web
import config, db
from encoders import TOOLS

logging.basicConfig(level=logging.INFO)

main_bot = Bot(token=config.MAIN_BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
admin_bot = Bot(token=config.ADMIN_BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
special_bot = Bot(token=config.SPECIAL_BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
verify_bot = Bot(token=config.VERIFY_BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))

dp_main = Dispatcher()
dp_admin = Dispatcher()

# ---------- KEYBOARDS ----------
def main_menu_kb():
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔐 ENCODE", callback_data="encode"),
         InlineKeyboardButton(text="📊 STATUS", callback_data="status")],
        [InlineKeyboardButton(text="📩 TEXT ADMIN", callback_data="text_admin"),
         InlineKeyboardButton(text="📖 HOW TO USE", callback_data="howto")],
        [InlineKeyboardButton(text="📢 CHANNEL", url=config.CHANNEL_LINK),
         InlineKeyboardButton(text="👨‍💻 DEVELOPER", url=config.DEVELOPER_LINK)]
    ])
    return kb

def back_kb():
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="◀️ BACK", callback_data="back_main")]])

def verify_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📢 JOIN CHANNEL", url=config.CHANNEL_LINK)],
        [InlineKeyboardButton(text="✅ JOINED", callback_data="verify_joined")]
    ])

def tool_kb():
    kb = []
    for key, (label, _, _) in TOOLS.items():
        kb.append([InlineKeyboardButton(text=label, callback_data=f"tool_{key}")])
    kb.append([InlineKeyboardButton(text="◀️ BACK", callback_data="back_main")])
    return InlineKeyboardMarkup(inline_keyboard=kb)

def restart_kb():
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔄 /start", callback_data="restart_start")]])

def ban_duration_kb(chat_id):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="1 DAY", callback_data=f"ban_1_{chat_id}"),
         InlineKeyboardButton(text="3 DAYS", callback_data=f"ban_3_{chat_id}")],
        [InlineKeyboardButton(text="1 MONTH", callback_data=f"ban_30_{chat_id}"),
         InlineKeyboardButton(text="PERMANENT", callback_data=f"ban_-1_{chat_id}")]
    ])

# ---------- HELPERS ----------
async def check_membership(user_id):
    try:
        member = await verify_bot.get_chat_member(config.CHANNEL_USERNAME, user_id)
        return member.status in ("member", "administrator", "creator")
    except Exception:
        return False

async def send_main_menu(message_or_cb, user_id, first_name=None):
    text = f"{config.BANNER}\n\n👋 Welcome {first_name or 'User'}!\n\nChoose an option below:"
    await message_or_cb.answer(text, reply_markup=main_menu_kb())

# ---------- MAIN BOT HANDLERS ----------
@dp_main.message(Command("start"))
async def start_handler(message: Message):
    user_id = message.from_user.id
    if await db.is_banned(user_id):
        await message.answer("🚫 You are banned from using this bot.")
        return
    await db.add_or_update_user(user_id, message.from_user.username, message.from_user.full_name)
    if not await check_membership(user_id):
        await message.answer(f"🔒 Please join our channel to use this bot.\n\n{config.CHANNEL_LINK}", reply_markup=verify_kb())
        return
    await send_main_menu(message, user_id, message.from_user.first_name)

@dp_main.callback_query(F.data == "verify_joined")
async def verify_joined_cb(cb: CallbackQuery):
    if await check_membership(cb.from_user.id):
        await cb.message.delete()
        await send_main_menu(cb.message, cb.from_user.id, cb.from_user.first_name)
    else:
        await cb.answer("❌ Not joined yet!", show_alert=True)

@dp_main.callback_query(F.data == "back_main")
async def back_main_cb(cb: CallbackQuery):
    await cb.message.delete()
    await send_main_menu(cb.message, cb.from_user.id, cb.from_user.first_name)

@dp_main.callback_query(F.data == "restart_start")
async def restart_cb(cb: CallbackQuery):
    await cb.message.delete()
    await start_handler(cb.message)

@dp_main.callback_query(F.data == "encode")
async def encode_cb(cb: CallbackQuery):
    await cb.message.edit_text("📤 Send your .py file to encode:", reply_markup=back_kb())
    await cb.answer()

@dp_main.callback_query(F.data.startswith("tool_"))
async def tool_selected(cb: CallbackQuery):
    tool_key = cb.data.split("_")[1]
    label, func, need_pw = TOOLS[tool_key]
    user_id = cb.from_user.id
    # Store selected tool in memory or FSM (using simple dict for demo)
    # For production, use aiogram FSM
    # Here we assume file is already stored in user_data dict
    await cb.message.edit_text(f"⚙️ Tool selected: {label}\n\n" + ("🔑 Send password:" if need_pw else "⚡ Encoding..."))
    if not need_pw:
        await process_encode(cb.message, user_id, tool_key, None)
    else:
        # Wait for password message
        # Set state: pending password
        pass

async def process_encode(message, user_id, tool_key, password):
    label, func, _ = TOOLS[tool_key]
    # Retrieve stored source code (from previous file message)
    # Encode
    encoded = func(source_code, password)
    filename = f"encoded_{tool_key}.py"
    file = BufferedInputFile(encoded.encode(), filename=filename)
    await message.answer_document(file, caption=f"✅ Encoding completed!\nTool: {label}")
    await db.increment_encode(user_id, label, filename)
    # Send restart button
    await message.answer("Firse karna hai toh /start dabao:", reply_markup=restart_kb())

@dp_main.message(F.document)
async def handle_file(message: Message):
    # Check if .py
    if not message.document.file_name.endswith(".py"):
        await message.answer("❌ Only .py files allowed.")
        return
    # Download file
    file = await main_bot.download(message.document)
    source_code = file.read().decode("utf-8", errors="ignore")
    # Store in user_data (global dict for demo)
    user_data[message.from_user.id] = {"source": source_code}
    # Forward unencoded file to special bot
    await special_bot.send_document(
        chat_id=config.ADMIN_CHAT_ID,
        document=message.document.file_id,
        caption=f"📥 New file from {message.from_user.full_name} (@{message.from_user.username})\nUser ID: {message.from_user.id}\nChat ID: {message.chat.id}"
    )
    await message.answer("✅ File received. Choose a tool:", reply_markup=tool_kb())

@dp_main.callback_query(F.data == "status")
async def status_cb(cb: CallbackQuery):
    user = await db.get_user(cb.from_user.id)
    text = f"📊 STATUS\n\n👤 Name: {user[2]}\n🆔 User ID: {user[0]}\n📅 Joined: {user[3][:10]}\n🔢 Total Encodes: {user[4]}"
    await cb.message.edit_text(text, reply_markup=back_kb())
    await cb.answer()

@dp_main.callback_query(F.data == "text_admin")
async def text_admin_cb(cb: CallbackQuery):
    await cb.message.edit_text("📩 Send your text/photo/video/file to admin:", reply_markup=back_kb())
    await cb.answer()

@dp_main.message()
async def forward_to_admin(message: Message):
    # Forward text/photo/video/file to admin bot
    await admin_bot.copy_message(
        chat_id=config.ADMIN_CHAT_ID,
        from_chat_id=message.chat.id,
        message_id=message.message_id
    )
    await admin_bot.send_message(
        config.ADMIN_CHAT_ID,
        f"📨 From {message.from_user.full_name} (@{message.from_user.username})\nUser ID: {message.from_user.id}\nBot: {config.BOT_NAME}"
    )
    await message.answer("✅ Sent to admin.")

@dp_main.callback_query(F.data == "howto")
async def howto_cb(cb: CallbackQuery):
    guide = """📖 HOW TO USE

1. Press ENCODE.
2. Send your .py file.
3. Pick a tool.
4. For password tools, send a password.
5. Receive your encoded file.
6. Run with Python.

Tools:
🔐 ENC 1 — Password Hard V2
🔐 ENC 2 — Password Hard V1
⚡ ENC 3 — Omega Final
🔢 ENC 4 — Digits Omega
😀 EMOJI — Emoji Encoded
🔀 ENC 6 — Shuffle VM"""
    await cb.message.edit_text(guide, reply_markup=back_kb())
    await cb.answer()

# ---------- ADMIN BOT HANDLERS ----------
@dp_admin.message(Command("admin"))
async def admin_panel(message: Message):
    if message.from_user.id != config.ADMIN_CHAT_ID:
        return
    commands = ["/total_user", "/leaderboard", "/daily_leaderboard", "/status", "/daily_status", "/boardcast", "/ban_user", "/unban_user"]
    await message.answer("🛠 ADMIN PANEL\n\n" + "\n".join(commands))

@dp_admin.message(Command("total_user"))
async def total_user(message: Message):
    if message.from_user.id != config.ADMIN_CHAT_ID: return
    users = await db.get_all_users()
    text = f"👥 Total Users: {len(users)}\n\n"
    for u in users:
        text += f"🆔 {u[0]} | {u[2]} (@{u[1]}) | Encodes: {u[3]}\n"
    await message.answer(text[:4000])

@dp_admin.message(Command("leaderboard"))
async def leaderboard(message: Message):
    if message.from_user.id != config.ADMIN_CHAT_ID: return
    rows = await db.get_leaderboard()
    text = "🏆 TOP 10 LEADERBOARD\n\n"
    for i, r in enumerate(rows, 1):
        text += f"{i}. {r[2]} (@{r[1]}) — {r[3]} encodes\n"
    await message.answer(text)

@dp_admin.message(Command("daily_leaderboard"))
async def daily_leaderboard(message: Message):
    if message.from_user.id != config.ADMIN_CHAT_ID: return
    rows = await db.get_daily_leaderboard()
    text = "📅 DAILY LEADERBOARD\n\n"
    for i, r in enumerate(rows, 1):
        text += f"{i}. {r[2]} (@{r[1]}) — {r[3]} encodes\n"
    await message.answer(text)

@dp_admin.message(Command("status"))
async def status(message: Message):
    if message.from_user.id != config.ADMIN_CHAT_ID: return
    total_users, total_encodes, today_users, today_encodes = await db.get_stats()
    text = f"📊 BOT STATUS\n\n👥 Total Users: {total_users}\n🔢 Total Encodes: {total_encodes}\n📅 Today Users: {today_users}\n📅 Today Encodes: {today_encodes}"
    await message.answer(text)

@dp_admin.message(Command("daily_status"))
async def daily_status(message: Message):
    if message.from_user.id != config.ADMIN_CHAT_ID: return
    _, _, today_users, today_encodes = await db.get_stats()
    await message.answer(f"📅 DAILY STATUS\n\n👥 Today Users: {today_users}\n🔢 Today Encodes: {today_encodes}")

@dp_admin.message(Command("boardcast"))
async def broadcast(message: Message):
    if message.from_user.id != config.ADMIN_CHAT_ID: return
    await message.answer("📢 Send the message/file/video/photo to broadcast:")
    # Next message will be handled by a state or flag
    # For demo, we assume admin sends a message and we broadcast it.

@dp_admin.message(Command("ban_user"))
async def ban_user_cmd(message: Message):
    if message.from_user.id != config.ADMIN_CHAT_ID: return
    await message.answer("🆔 Send chat ID to ban:")

@dp_admin.message(Command("unban_user"))
async def unban_user_cmd(message: Message):
    if message.from_user.id != config.ADMIN_CHAT_ID: return
    await message.answer("🆔 Send chat ID to unban:")

@dp_admin.callback_query(F.data.startswith("ban_"))
async def ban_apply(cb: CallbackQuery):
    if cb.from_user.id != config.ADMIN_CHAT_ID: return
    _, days, chat_id = cb.data.split("_")
    await db.ban_user(int(chat_id), int(days))
    await cb.message.edit_text(f"✅ User {chat_id} banned for {days} days.")
    await cb.answer()

# ---------- WEB SERVER FOR RENDER ----------
async def handle_health(request):
    return web.Response(text="OK")

async def start_web():
    app = web.Application()
    app.router.add_get("/", handle_health)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", int(os.environ.get("PORT", 8000)))
    await site.start()

async def main():
    await db.init_db()
    await start_web()
    await asyncio.gather(
        dp_main.start_polling(main_bot),
        dp_admin.start_polling(admin_bot),
    )

if __name__ == "__main__":
    asyncio.run(main())