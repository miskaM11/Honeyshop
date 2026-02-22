# admin.py

from aiogram import Router, F
from aiogram.types import (
    Message,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    CallbackQuery
)
from aiogram.filters import Command
from aiogram.fsm.state import StatesGroup, State
from aiogram.fsm.context import FSMContext
import aiosqlite

from config import ADMIN_IDS, DB_NAME

router = Router()


# ==============================
# FSM СОСТОЯНИЯ
# ==============================
class AdminStates(StatesGroup):
    waiting_product_name = State()
    waiting_product_description = State()
    waiting_product_price = State()
    waiting_notification_text = State()
    waiting_unavailable_product = State()

    # НОВОЕ
    editing_product_select = State()
    editing_field_select = State()
    editing_new_value = State()


# ==============================
# КЛАВИАТУРА АДМИНА
# ==============================
def admin_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📦 Список товаров", callback_data="admin_list")],
        [InlineKeyboardButton(text="➕ Добавить товар", callback_data="admin_add")],
        [InlineKeyboardButton(text="✏ Редактировать товар", callback_data="admin_edit")],
        [InlineKeyboardButton(text="📢 Отправить уведомление", callback_data="admin_notify")],
        [InlineKeyboardButton(text="❌ Снять с наличия", callback_data="admin_unavailable")]
    ])


# ==============================
# КОМАНДА /admin
# ==============================
@router.message(Command("admin"))
async def admin_panel(message: Message):
    if message.from_user.id not in ADMIN_IDS:
        return

    await message.answer(
        "🔧 <b>Панель администратора</b>",
        reply_markup=admin_keyboard()
    )


# ==============================
# 📦 СПИСОК ТОВАРОВ
# ==============================
@router.callback_query(F.data == "admin_list")
async def admin_list(callback: CallbackQuery):
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute(
            "SELECT name, price, is_available FROM products"
        )
        products = await cursor.fetchall()
        await cursor.close()

    if not products:
        await callback.message.answer("Товаров нет.")
        return

    text = "📦 <b>Список товаров:</b>\n\n"

    for name, price, is_available in products:
        status = "✅ В наличии" if is_available else "❌ Нет в наличии"
        text += f"<b>{name}</b>\nЦена: {price}\n{status}\n\n"

    await callback.message.answer(text)


# ==============================
# ➕ ДОБАВИТЬ ТОВАР
# ==============================
@router.callback_query(F.data == "admin_add")
async def admin_add_start(callback: CallbackQuery, state: FSMContext):
    await state.set_state(AdminStates.waiting_product_name)
    await callback.message.answer("Введите название товара:")


@router.message(AdminStates.waiting_product_name)
async def admin_add_name(message: Message, state: FSMContext):
    await state.update_data(name=message.text)
    await state.set_state(AdminStates.waiting_product_description)
    await message.answer("Введите описание товара:")


@router.message(AdminStates.waiting_product_description)
async def admin_add_desc(message: Message, state: FSMContext):
    await state.update_data(description=message.text)
    await state.set_state(AdminStates.waiting_product_price)
    await message.answer("Введите цену товара:")


@router.message(AdminStates.waiting_product_price)
async def admin_add_price(message: Message, state: FSMContext):
    data = await state.get_data()

    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("""
            INSERT INTO products (name, description, price)
            VALUES (?, ?, ?)
            ON CONFLICT(name) DO UPDATE SET
                description=excluded.description,
                price=excluded.price
        """, (data["name"], data["description"], message.text))

        await db.commit()

    await message.answer("✅ Товар сохранён.")
    await state.clear()


# ==============================
# 📢 УВЕДОМЛЕНИЕ О НАЛИЧИИ
# ==============================
@router.callback_query(F.data == "admin_notify")
async def notify_select(callback: CallbackQuery):
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute("SELECT name FROM products")
        products = await cursor.fetchall()
        await cursor.close()

    if not products:
        await callback.message.answer("Нет товаров.")
        return

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=name[0], callback_data=f"notify_{name[0]}")]
        for name in products
    ])

    await callback.message.answer("Выберите товар:", reply_markup=keyboard)


@router.callback_query(F.data.startswith("notify_"))
async def notify_text(callback: CallbackQuery, state: FSMContext):
    product_name = callback.data.replace("notify_", "")
    await state.update_data(product_name=product_name)
    await state.set_state(AdminStates.waiting_notification_text)

    await callback.message.answer("Введите текст уведомления:")


@router.message(AdminStates.waiting_notification_text)
async def send_notification(message: Message, state: FSMContext):
    data = await state.get_data()
    product_name = data["product_name"]

    async with aiosqlite.connect(DB_NAME) as db:

        # Отмечаем как доступный
        await db.execute(
            "UPDATE products SET is_available=1 WHERE name=?",
            (product_name,)
        )

        # Получаем только заинтересованных
        cursor = await db.execute("""
            SELECT users.telegram_id
            FROM user_interests
            JOIN users ON users.id = user_interests.user_id
            JOIN products ON products.id = user_interests.product_id
            WHERE products.name=?
        """, (product_name,))

        users = await cursor.fetchall()
        await cursor.close()
        await db.commit()

    for (telegram_id,) in users:
        await message.bot.send_message(telegram_id, message.text)

    await message.answer(
        f"✅ Уведомление отправлено {len(users)} пользователям."
    )

    await state.clear()


# ==============================
# ❌ СНЯТЬ С НАЛИЧИЯ
# ==============================
@router.callback_query(F.data == "admin_unavailable")
async def make_unavailable(callback: CallbackQuery, state: FSMContext):
    await state.set_state(AdminStates.waiting_unavailable_product)
    await callback.message.answer("Введите название товара для снятия с наличия:")


@router.message(AdminStates.waiting_unavailable_product)
async def confirm_unavailable(message: Message, state: FSMContext):
    product_name = message.text.strip()

    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            "UPDATE products SET is_available=0 WHERE name=?",
            (product_name,)
        )
        await db.commit()

    await message.answer("❌ Товар снят с наличия.")
    await state.clear()
# ==================================
# ✏ РЕДАКТИРОВАНИЕ ТОВАРА
# ==================================
@router.callback_query(F.data == "admin_edit")
async def edit_product_start(callback: CallbackQuery, state: FSMContext):

    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute("SELECT id, name FROM products")
        products = await cursor.fetchall()
        await cursor.close()

    if not products:
        await callback.message.answer("Нет товаров для редактирования.")
        return

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=name, callback_data=f"edit_{pid}")]
        for pid, name in products
    ])

    await state.set_state(AdminStates.editing_product_select)

    await callback.message.answer(
        "Выберите товар для редактирования:",
        reply_markup=keyboard
    )
@router.callback_query(F.data.startswith("edit_"))
async def edit_field_select(callback: CallbackQuery, state: FSMContext):

    product_id = int(callback.data.replace("edit_", ""))

    await state.update_data(product_id=product_id)
    await state.set_state(AdminStates.editing_field_select)

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✏ Название", callback_data="field_name")],
        [InlineKeyboardButton(text="📝 Описание", callback_data="field_description")],
        [InlineKeyboardButton(text="💰 Цена", callback_data="field_price")]
    ])

    await callback.message.answer(
        "Что хотите изменить?",
        reply_markup=keyboard
    )
@router.callback_query(F.data.startswith("field_"))
async def edit_new_value(callback: CallbackQuery, state: FSMContext):

    field = callback.data.replace("field_", "")

    await state.update_data(field=field)
    await state.set_state(AdminStates.editing_new_value)

    await callback.message.answer("Введите новое значение:")
@router.message(AdminStates.editing_new_value)
async def save_new_value(message: Message, state: FSMContext):

    data = await state.get_data()
    product_id = data["product_id"]
    field = data["field"]

    new_value = message.text.strip()

    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            f"UPDATE products SET {field}=? WHERE id=?",
            (new_value, product_id)
        )
        await db.commit()

    await message.answer("✅ Товар успешно обновлён.")
    await state.clear()