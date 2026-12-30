import aiosqlite
from datetime import datetime, timedelta

DB_PATH = "zyksu.db"

async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                full_name TEXT,
                joined_date TEXT,
                total_encodes INTEGER DEFAULT 0,
                banned_until TEXT
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS encodes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                tool TEXT,
                filename TEXT,
                timestamp TEXT
            )
        """)
        await db.commit()

async def add_or_update_user(user_id, username, full_name):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            INSERT INTO users (user_id, username, full_name, joined_date)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                username=excluded.username,
                full_name=excluded.full_name
        """, (user_id, username, full_name, datetime.utcnow().isoformat()))
        await db.commit()

async def is_banned(user_id):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT banned_until FROM users WHERE user_id=?", (user_id,)) as cur:
            row = await cur.fetchone()
            if row and row[0]:
                return datetime.fromisoformat(row[0]) > datetime.utcnow()
    return False

async def ban_user(user_id, duration_days):
    until = None if duration_days == -1 else (datetime.utcnow() + timedelta(days=duration_days)).isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET banned_until=? WHERE user_id=?", (until, user_id))
        await db.commit()

async def unban_user(user_id):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET banned_until=NULL WHERE user_id=?", (user_id,))
        await db.commit()

async def increment_encode(user_id, tool, filename):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET total_encodes=total_encodes+1 WHERE user_id=?", (user_id,))
        await db.execute("INSERT INTO encodes (user_id, tool, filename, timestamp) VALUES (?, ?, ?, ?)",
                         (user_id, tool, filename, datetime.utcnow().isoformat()))
        await db.commit()

async def get_user(user_id):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT * FROM users WHERE user_id=?", (user_id,)) as cur:
            return await cur.fetchone()

async def get_all_users():
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT user_id, username, full_name, total_encodes FROM users") as cur:
            return await cur.fetchall()

async def get_leaderboard(limit=10):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT user_id, username, full_name, total_encodes FROM users ORDER BY total_encodes DESC LIMIT ?", (limit,)) as cur:
            return await cur.fetchall()

async def get_daily_leaderboard(limit=10):
    today = datetime.utcnow().date().isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("""
            SELECT u.user_id, u.username, u.full_name, COUNT(e.id) as cnt
            FROM encodes e JOIN users u ON e.user_id=u.user_id
            WHERE DATE(e.timestamp)=?
            GROUP BY e.user_id ORDER BY cnt DESC LIMIT ?
        """, (today, limit)) as cur:
            return await cur.fetchall()

async def get_stats():
    today = datetime.utcnow().date().isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM users") as cur:
            total_users = (await cur.fetchone())[0]
        async with db.execute("SELECT COUNT(*) FROM encodes") as cur:
            total_encodes = (await cur.fetchone())[0]
        async with db.execute("SELECT COUNT(*) FROM encodes WHERE DATE(timestamp)=?", (today,)) as cur:
            today_encodes = (await cur.fetchone())[0]
        async with db.execute("SELECT COUNT(DISTINCT user_id) FROM encodes WHERE DATE(timestamp)=?", (today,)) as cur:
            today_users = (await cur.fetchone())[0]
    return total_users, total_encodes, today_users, today_encodes