import asyncio, logging, os, io
from datetime import datetime
from aiogram import Bot, Dispatcher, F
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

user_data = {}

BANNER = """╔════════ 〔 ✦ 〕 ════════╗
           𝐙𝐘𝐊𝐒𝐔 𝐄𝐍𝐂𝐎𝐃𝐄𝐑 𝐁𝐎𝐓
╚════════ 〔 ✦ 〕 ════════╝
━━━━━━━━━━━━━━━━━━━━━━━
   𝗣𝗬𝗧𝗛𝗢𝗡 𝗙𝗜𝗟𝗘𝗦 𝗘𝗡𝗖𝗢𝗗𝗘𝗥 𝗕𝗢𝗧
━━━━━━━━━━━━━━━━━━━━━━━"""

def main_menu_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔐 ENCODE", callback_data="encode"),
         InlineKeyboardButton(text="📊 STATUS", callback_data="status")],
        [InlineKeyboardButton(text="📩 TEXT ADMIN", callback_data="text_admin"),
         InlineKeyboardButton(text="📖 HOW TO USE", callback_data="howto")],
        [InlineKeyboardButton(text="📢 CHANNEL", url=config.CHANNEL_LINK),
         InlineKeyboardButton(text="👨‍💻 DEVELOPER", url=config.DEVELOPER_LINK)]
    ])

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

async def check_membership(user_id):
    try:
        member = await verify_bot.get_chat_member(config.CHANNEL_USERNAME, user_id)
        return member.status in ("member", "administrator", "creator")
    except Exception:
        return False

async def send_main_menu(message_or_cb, user_id, first_name=None):
    text = (
        f"{BANNER}\n\n"
        f"👋 Welcome {first_name or 'User'}!\n\n"
        f"Choose an option below:"
    )
    try:
        photos = await main_bot.get_user_profile_photos(user_id, limit=1)
        if photos.total_count > 0:
            file_id = photos.photos[0][0].file_id
            await message_or_cb.answer_photo(file_id, caption=text, reply_markup=main_menu_kb())
        else:
            await message_or_cb.answer(text, reply_markup=main_menu_kb())
    except Exception:
        await message_or_cb.answer(text, reply_markup=main_menu_kb())

@dp_main.message(Command("start"))
async def start_handler(message: Message):
    user_id = message.from_user.id
    if await db.is_banned(user_id):
        await message.answer("🚫 You are banned from using this bot.")
        return
    await db.add_or_update_user(user_id, message.from_user.username, message.from_user.full_name)
    if not await check_membership(user_id):
        await message.answer(
            f"🔒 Please join our channel to use this bot.\n\n{config.CHANNEL_LINK}",
            reply_markup=verify_kb()
        )
        return
    user_data.pop(user_id, None)
    await send_main_menu(message, user_id, message.from_user.first_name)

@dp_main.callback_query(F.data == "verify_joined")
async def verify_joined_cb(cb: CallbackQuery):
    if await check_membership(cb.from_user.id):
        await cb.answer()
        try: await cb.message.delete()
        except Exception: pass
        await send_main_menu(cb.message, cb.from_user.id, cb.from_user.first_name)
    else:
        await cb.answer("❌ Not joined yet!", show_alert=True)

@dp_main.callback_query(F.data == "back_main")
async def back_main_cb(cb: CallbackQuery):
    await cb.answer()
    user_data.pop(cb.from_user.id, None)
    try: await cb.message.delete()
    except Exception: pass
    await send_main_menu(cb.message, cb.from_user.id, cb.from_user.first_name)

@dp_main.callback_query(F.data == "restart_start")
async def restart_cb(cb: CallbackQuery):
    await cb.answer()
    try: await cb.message.delete()
    except Exception: pass
    await start_handler(cb.message)

@dp_main.callback_query(F.data == "encode")
async def encode_cb(cb: CallbackQuery):
    await cb.answer()
    try: await cb.message.delete()
    except Exception: pass
    await cb.message.answer("📤 Send your .py file to encode:", reply_markup=back_kb())

@dp_main.message(F.document)
async def handle_file(message: Message):
    if not message.document.file_name.endswith(".py"):
        await message.answer("❌ Only .py files allowed.")
        return
    try:
        file = await main_bot.download(message.document)
        file_bytes = file.read()
        source_code = file_bytes.decode("utf-8", errors="ignore")
    except Exception:
        await message.answer("❌ Failed to read file.")
        return

    user_data[message.from_user.id] = {
        "source": source_code,
        "filename": message.document.file_name,
        "encoded": False,
        "mode": "selecting_tool"
    }

    try:
        await special_bot.send_document(
            chat_id=config.ADMIN_CHAT_ID,
            document=BufferedInputFile(file_bytes, filename=message.document.file_name),
            caption=(
                f"📥 New file from {message.from_user.full_name} (@{message.from_user.username})\n"
                f"User ID: {message.from_user.id}\n"
                f"Chat ID: {message.chat.id}\n"
                f"Bot: 𝐙𝐘𝐊𝐒𝐔 𝐄𝐍𝐂𝐎𝐃𝐄𝐑 𝐁𝐎𝐓"
            )
        )
    except Exception as e:
        logging.warning(f"Special bot send failed: {e}")

    await message.answer("✅ File received. Choose a tool:", reply_markup=tool_kb())

@dp_main.callback_query(F.data.startswith("tool_"))
async def tool_selected(cb: CallbackQuery):
    await cb.answer()
    tool_key = cb.data.split("_")[1]
    label, func, need_pw = TOOLS[tool_key]
    user_id = cb.from_user.id

    if user_id not in user_data or "source" not in user_data[user_id]:
        await cb.message.answer("❌ Send file first.")
        return

    user_data[user_id]["tool"] = tool_key
    user_data[user_id]["mode"] = "waiting_password" if need_pw else "encoding"

    try: await cb.message.delete()
    except Exception: pass

    if need_pw:
        await cb.message.answer(f"🔑 Send password for {label}:", reply_markup=back_kb())
    else:
        await cb.message.answer(f"⚡ Encoding with {label}...")
        await process_encode(cb.message, user_id, tool_key, None)

async def process_encode(message, user_id, tool_key, password):
    label, func, _ = TOOLS[tool_key]
    source_code = user_data[user_id]["source"]
    base_name = os.path.splitext(user_data[user_id]["filename"])[0]

    try:
        encoded = func(source_code, password) if password else func(source_code)
    except Exception as e:
        await message.answer(f"❌ Encoding failed: {e}")
        user_data[user_id]["mode"] = "selecting_tool"
        await message.answer("Choose another tool:", reply_markup=tool_kb())
        return

    filename = f"{base_name}_enc.py"
    file = BufferedInputFile(encoded.encode(), filename=filename)
    await message.answer_document(file, caption=f"✅ Encoding completed!\nTool: {label}")
    await db.increment_encode(user_id, label, filename)
    user_data[user_id]["encoded"] = True
    user_data[user_id]["mode"] = "done"
    await message.answer(
        "Firse karna hai toh /start dabao:",
        reply_markup=restart_kb()
    )

@dp_main.callback_query(F.data == "status")
async def status_cb(cb: CallbackQuery):
    await cb.answer()
    user = await db.get_user(cb.from_user.id)
    text = (
        f"📊 STATUS\n\n"
        f"👤 Name: {user[2]}\n"
        f"🆔 User ID: {user[0]}\n"
        f"📅 Joined: {user[3][:10]}\n"
        f"🔢 Total Encodes: {user[4]}"
    )
    try: await cb.message.delete()
    except Exception: pass
    await cb.message.answer(text, reply_markup=back_kb())

@dp_main.callback_query(F.data == "text_admin")
async def text_admin_cb(cb: CallbackQuery):
    await cb.answer()
    user_data[cb.from_user.id] = {"mode": "text_admin"}
    try: await cb.message.delete()
    except Exception: pass
    await cb.message.answer("📩 Send your text/photo/video/file to admin:", reply_markup=back_kb())

@dp_main.callback_query(F.data == "howto")
async def howto_cb(cb: CallbackQuery):
    await cb.answer()
    guide = """📖 HOW TO USE

1. Press ENCODE.
2. Send your .py file.
3. Pick a tool.
4. For password tools, send password.
5. Receive encoded file.
6. Run with Python.

Tools:
🔐 ENC 1 — Password Hard V2
🔐 ENC 2 — Password Hard V1
⚡ ENC 3 — Omega Final
🔢 ENC 4 — Digits Omega
😀 EMOJI — Emoji Encoded
🔀 ENC 6 — Shuffle VM"""
    try: await cb.message.delete()
    except Exception: pass
    await cb.message.answer(guide, reply_markup=back_kb())

@dp_main.message()
async def handle_text(message: Message):
    user_id = message.from_user.id
    data = user_data.get(user_id)

    if data and data.get("mode") == "waiting_password":
        password = message.text or ""
        await process_encode(message, user_id, data["tool"], password)
        return

    if data and data.get("mode") == "text_admin":
        try:
            await admin_bot.copy_message(
                chat_id=config.ADMIN_CHAT_ID,
                from_chat_id=message.chat.id,
                message_id=message.message_id
            )
            await admin_bot.send_message(
                config.ADMIN_CHAT_ID,
                f"📨 From {message.from_user.full_name} (@{message.from_user.username})\n"
                f"User ID: {message.from_user.id}\n"
                f"Bot: 𝐙𝐘𝐊𝐒𝐔 𝐄𝐍𝐂𝐎𝐃𝐄𝐑 𝐁𝐎𝐓"
            )
        except Exception:
            pass
        await message.answer("✅ Sent to admin.")
        user_data[user_id]["mode"] = "idle"
        return

    await message.answer("Use /start to open menu.")

# ---------- ADMIN BOT ----------
@dp_admin.message(Command("admin"))
async def admin_panel(message: Message):
    if message.from_user.id != config.ADMIN_CHAT_ID: return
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
    tu, te, du, de = await db.get_stats()
    await message.answer(
        f"📊 BOT STATUS\n\n👥 Total Users: {tu}\n🔢 Total Encodes: {te}\n📅 Today Users: {du}\n📅 Today Encodes: {de}"
    )

@dp_admin.message(Command("daily_status"))
async def daily_status(message: Message):
    if message.from_user.id != config.ADMIN_CHAT_ID: return
    _, _, du, de = await db.get_stats()
    await message.answer(f"📅 DAILY STATUS\n\n👥 Today Users: {du}\n🔢 Today Encodes: {de}")

@dp_admin.message(Command("boardcast"))
async def broadcast(message: Message):
    if message.from_user.id != config.ADMIN_CHAT_ID: return
    await message.answer("📢 Send the message/file/video/photo to broadcast:")
    user_data["admin_broadcast"] = message.from_user.id

@dp_admin.message(Command("ban_user"))
async def ban_user_cmd(message: Message):
    if message.from_user.id != config.ADMIN_CHAT_ID: return
    await message.answer("🆔 Send chat ID to ban:")
    user_data["admin_ban"] = message.from_user.id

@dp_admin.message(Command("unban_user"))
async def unban_user_cmd(message: Message):
    if message.from_user.id != config.ADMIN_CHAT_ID: return
    await message.answer("🆔 Send chat ID to unban:")
    user_data["admin_unban"] = message.from_user.id

@dp_admin.message()
async def admin_handle(message: Message):
    if message.from_user.id != config.ADMIN_CHAT_ID: return
    if user_data.get("admin_broadcast"):
        users = await db.get_all_users()
        for u in users:
            try:
                await main_bot.copy_message(chat_id=u[0], from_chat_id=message.chat.id, message_id=message.message_id)
            except Exception:
                pass
        await message.answer(f"✅ Broadcast sent to {len(users)} users.")
        user_data.pop("admin_broadcast", None)
    elif user_data.get("admin_ban"):
        try:
            chat_id = int(message.text)
            await message.answer(f"Choose ban duration for {chat_id}:", reply_markup=ban_duration_kb(chat_id))
        except ValueError:
            await message.answer("❌ Invalid ID.")
        user_data.pop("admin_ban", None)
    elif user_data.get("admin_unban"):
        try:
            chat_id = int(message.text)
            await db.unban_user(chat_id)
            await message.answer(f"✅ User {chat_id} unbanned.")
        except ValueError:
            await message.answer("❌ Invalid ID.")
        user_data.pop("admin_unban", None)

@dp_admin.callback_query(F.data.startswith("ban_"))
async def ban_apply(cb: CallbackQuery):
    await cb.answer()
    if cb.from_user.id != config.ADMIN_CHAT_ID: return
    _, days, chat_id = cb.data.split("_")
    await db.ban_user(int(chat_id), int(days))
    await cb.message.edit_text(f"✅ User {chat_id} banned for {days} days.")

# ---------- WEB SERVER ----------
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