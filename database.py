# database.py

import aiosqlite
from config import DB_NAME


async def init_db():
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_id INTEGER UNIQUE
        )
        """)

        await db.execute("""
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE,
            description TEXT,
            price TEXT,
            is_available INTEGER DEFAULT 0
        )
        """)

        await db.execute("""
        CREATE TABLE IF NOT EXISTS user_interests (
            user_id INTEGER,
            product_id INTEGER,
            last_interest_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, product_id)
        )
        """)

        await db.commit()


async def add_user(telegram_id: int):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            "INSERT OR IGNORE INTO users (telegram_id) VALUES (?)",
            (telegram_id,)
        )
        await db.commit()


async def save_interest(telegram_id: int, product_name: str):
    async with aiosqlite.connect(DB_NAME) as db:

        cursor = await db.execute(
            "SELECT id FROM users WHERE telegram_id=?",
            (telegram_id,)
        )
        user = await cursor.fetchone()
        await cursor.close()
        if not user:
            return

        cursor = await db.execute(
            "SELECT id FROM products WHERE LOWER(name)=?",
            (product_name.lower(),)
        )
        product = await cursor.fetchone()
        await cursor.close()
        if not product:
            return

        await db.execute("""
            INSERT INTO user_interests (user_id, product_id, last_interest_at)
            VALUES (?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(user_id, product_id)
            DO UPDATE SET last_interest_at=CURRENT_TIMESTAMP
        """, (user[0], product[0]))

        await db.commit()
