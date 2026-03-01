import aiosqlite
import time
from config import DB_PATH

async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute('''
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                full_name TEXT,
                premium_until INTEGER DEFAULT 0,
                created_at INTEGER
            )
        ''')
        await db.execute('''
            CREATE TABLE IF NOT EXISTS movies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT UNIQUE,
                file_id TEXT NOT NULL,
                poster TEXT,  -- yangi ustun: poster file_id
                title TEXT,
                episodes TEXT,
                country TEXT,
                language TEXT,
                year TEXT,
                genre TEXT,
                views INTEGER DEFAULT 0,
                created_at INTEGER
            )
        ''')
        await db.execute('''
            CREATE TABLE IF NOT EXISTS payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                amount INTEGER,
                status TEXT DEFAULT 'pending',
                created_at INTEGER,
                confirmed_at INTEGER
            )
        ''')
        await db.execute('''
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            )
        ''')
        await db.commit()

# ----------------- Foydalanuvchilar -----------------
async def add_user(user_id, username=None, full_name=None):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute('INSERT OR IGNORE INTO users (user_id, username, full_name, created_at) VALUES (?,?,?,?)',
                         (user_id, username, full_name, int(time.time())))
        await db.commit()

async def get_user(user_id):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute('SELECT * FROM users WHERE user_id = ?', (user_id,)) as cursor:
            return await cursor.fetchone()

async def set_premium(user_id, days):
    user = await get_user(user_id)
    now = int(time.time())
    if user and user[3] > now:
        new_until = user[3] + days * 86400
    else:
        new_until = now + days * 86400
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute('UPDATE users SET premium_until = ? WHERE user_id = ?', (new_until, user_id))
        await db.commit()
    return new_until

async def check_premium(user_id):
    user = await get_user(user_id)
    return user and user[3] > int(time.time())

async def premium_remaining(user_id):
    user = await get_user(user_id)
    if not user or user[3] <= int(time.time()):
        return "Muddati tugagan yoki mavjud emas"
    remaining = user[3] - int(time.time())
    days = remaining // 86400
    hours = (remaining % 86400) // 3600
    minutes = (remaining % 3600) // 60
    return f"{days} kun, {hours} soat, {minutes} daqiqa"

async def get_all_users():
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute('SELECT user_id FROM users') as cursor:
            return [row[0] for row in await cursor.fetchall()]

# ----------------- Anime -----------------
async def add_movie(code, file_id, poster, title, episodes, country, language, year, genre):
    async with aiosqlite.connect(DB_PATH) as db:
        try:
            await db.execute('''
                INSERT INTO movies (code, file_id, poster, title, episodes, country, language, year, genre, created_at)
                VALUES (?,?,?,?,?,?,?,?,?,?)
            ''', (code, file_id, poster, title, episodes, country, language, year, genre, int(time.time())))
            await db.commit()
            return True
        except aiosqlite.IntegrityError:
            return False

async def get_movie(code):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute('SELECT * FROM movies WHERE code = ?', (code,)) as cursor:
            return await cursor.fetchone()

async def delete_movie(code):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute('DELETE FROM movies WHERE code = ?', (code,))
        await db.commit()

async def list_movies():
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute('SELECT code, title, views FROM movies ORDER BY created_at DESC') as cursor:
            return await cursor.fetchall()

async def increment_views(code):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute('UPDATE movies SET views = views + 1 WHERE code = ?', (code,))
        await db.commit()

# ----------------- To‘lovlar -----------------
async def add_payment(user_id, amount):
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute('INSERT INTO payments (user_id, amount, created_at) VALUES (?,?,?)',
                                   (user_id, amount, int(time.time())))
        await db.commit()
        return cursor.lastrowid

async def confirm_payment(payment_id):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute('UPDATE payments SET status = "confirmed", confirmed_at = ? WHERE id = ?',
                         (int(time.time()), payment_id))
        await db.commit()

# ----------------- Sozlamalar -----------------
async def get_setting(key, default=None):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute('SELECT value FROM settings WHERE key = ?', (key,)) as cursor:
            row = await cursor.fetchone()
            return row[0] if row else default

async def set_setting(key, value):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute('INSERT OR REPLACE INTO settings (key, value) VALUES (?,?)', (key, value))
        await db.commit()