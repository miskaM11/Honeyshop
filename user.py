# user.py

from aiogram import Router, F
from aiogram.types import (
    Message,
    ReplyKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardRemove
)
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
import aiosqlite

from config import DB_NAME, ADMIN_IDS, SHOP_MAP_URL

router = Router()


# ==========================================
# СОСТОЯНИЕ РЕЖИМА
# ==========================================
class UserMode(StatesGroup):
    user = State()
    admin = State()


# ==========================================
# СОЗДАНИЕ ПОСТОЯННОГО МЕНЮ
# ==========================================
async def main_menu_keyboard():
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute("SELECT name FROM products")
        products = await cursor.fetchall()
        await cursor.close()

    buttons = []

    for (name,) in products:
        buttons.append([KeyboardButton(text=name)])

    buttons.append([KeyboardButton(text="📍 Мы на карте")])

    return ReplyKeyboardMarkup(
        keyboard=buttons,
        resize_keyboard=True
    )


# ==========================================
# /start
# ==========================================
@router.message(CommandStart())
async def start_handler(message: Message, state: FSMContext):

    await state.set_state(UserMode.user)

    keyboard = await main_menu_keyboard()

    await message.answer(
        "🐝 Добро пожаловать!\n"
        "Вы в режиме пользователя.",
        reply_markup=keyboard
    )


# ==========================================
# ПЕРЕКЛЮЧЕНИЕ В РЕЖИМ АДМИНА
# ==========================================
@router.message(Command("admin"))
async def switch_to_admin(message: Message, state: FSMContext):

    if message.from_user.id not in ADMIN_IDS:
        return

    await state.set_state(UserMode.admin)

    await message.answer(
        "🔐 Вы перешли в режим администратора",
        reply_markup=ReplyKeyboardRemove()
    )


# ==========================================
# ПЕРЕКЛЮЧЕНИЕ В РЕЖИМ ПОЛЬЗОВАТЕЛЯ
# ==========================================
@router.message(Command("user"))
async def switch_to_user(message: Message, state: FSMContext):

    if message.from_user.id not in ADMIN_IDS:
        return

    await state.set_state(UserMode.user)

    keyboard = await main_menu_keyboard()

    await message.answer(
        "👤 Вы вернулись в режим пользователя",
        reply_markup=keyboard
    )


# ==========================================
# КНОПКА КАРТЫ
# ==========================================
@router.message(F.text == "📍 Мы на карте")
async def send_map(message: Message, state: FSMContext):

    if await state.get_state() == UserMode.admin:
        return

    await message.answer(f"📍 Мы находимся здесь:\n{SHOP_MAP_URL}")


# ==========================================
# ОБРАБОТКА ВЫБОРА ТОВАРА
# ==========================================
@router.message()
async def handle_product(message: Message, state: FSMContext):

    current_state = await state.get_state()

    # Если режим администратора — игнорируем
    if current_state == UserMode.admin:
        return

    # Не мешаем админу если он вне режима пользователя
    if message.from_user.id in ADMIN_IDS and current_state != UserMode.user:
        return

    if message.text.startswith("/"):
        return

    product_name = message.text.strip()

    async with aiosqlite.connect(DB_NAME) as db:

        cursor = await db.execute("""
            SELECT id, name, description, price, is_available
            FROM products
            WHERE LOWER(name) = LOWER(?)
        """, (product_name,))

        product = await cursor.fetchone()
        await cursor.close()

        if not product:
            await message.answer("Товар не найден")
            return

        product_id, name, desc, price, is_available = product

        # ===== СОХРАНЯЕМ ПОЛЬЗОВАТЕЛЯ =====
        await db.execute("""
            INSERT OR IGNORE INTO users (telegram_id)
            VALUES (?)
        """, (message.from_user.id,))

        cursor = await db.execute(
            "SELECT id FROM users WHERE telegram_id=?",
            (message.from_user.id,)
        )
        user_row = await cursor.fetchone()
        await cursor.close()

        user_id = user_row[0]

        # ===== СОХРАНЯЕМ ИНТЕРЕС =====
        await db.execute("""
            INSERT OR REPLACE INTO user_interests (user_id, product_id)
            VALUES (?, ?)
        """, (user_id, product_id))

        await db.commit()

    status = "✅ В наличии" if is_available else "❌ Сейчас нет в наличии"

    await message.answer(
        f"<b>{name}</b>\n\n"
        f"{desc}\n\n"
        f"Цена: {price}\n"
        f"{status}"
    )