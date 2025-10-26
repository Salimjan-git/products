import asyncio
import json
from decimal import Decimal
from aiogram import Bot, Dispatcher, types, F
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import Command
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from config import BOT_TOKEN, DB_CONFIG
from database import Database

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
db = Database(DB_CONFIG)


class RegisterStates(StatesGroup):
    waiting_for_name = State()

class AddDishStates(StatesGroup):
    waiting_for_photo = State()
    waiting_for_info = State()

class UpdateDishStates(StatesGroup):
    waiting_for_info = State()


user_kb = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="🍴 Меню")],
        [KeyboardButton(text="🛒 Корзина")]
    ],
    resize_keyboard=True
)

admin_kb = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="➕ Иловаи блюдо")],
        [KeyboardButton(text="📋 Ҳамаи блюдаҳо")],
        [KeyboardButton(text="📦 Фармоишҳо")]
    ],
    resize_keyboard=True
)


@dp.message(Command("start"))
async def start_cmd(message: types.Message, state: FSMContext):
    await state.clear()
    user = await db.get_user(message.from_user.id)
    if not user:
        await state.set_state(RegisterStates.waiting_for_name)
        await message.answer("Хуш омадед! Лутфан номи аввал ва насабатонро нависед дар формат:\nFirstname Lastname")
        return

    if user["is_admin"]:
        await message.answer("Хуш омадед, Админ!", reply_markup=admin_kb)
    else:
        await message.answer("Хуш омадед ба менюи онлайн!", reply_markup=user_kb)


@dp.message(RegisterStates.waiting_for_name)
async def register_user(message: types.Message, state: FSMContext):
    parts = message.text.split()
    if len(parts) < 2:
        return await message.answer("❌ Формат нодуруст! Лутфан дар формат: Firstname Lastname")
    
    firstname = parts[0]
    lastname = ' '.join(parts[1:])
    
    await db.add_user(message.from_user.id, message.from_user.username, firstname, lastname)
    await state.clear()

    
    if message.from_user.id == 7134380577:
        async with db.pool.acquire() as conn:
            await conn.execute("UPDATE users SET is_admin=TRUE WHERE telegram_id=$1", message.from_user.id)

    user = await db.get_user(message.from_user.id)
    if user["is_admin"]:
        await message.answer("Хуш омадед, Админ!", reply_markup=admin_kb)
    else:
        await message.answer("Хуш омадед ба менюи онлайн!", reply_markup=user_kb)

@dp.message(F.text == "➕ Иловаи блюдо")
async def start_add_dish(message: types.Message, state: FSMContext):
    user = await db.get_user(message.from_user.id)
    if not user or not user["is_admin"]:
        return await message.answer("⛔ Ба шумо иҷозат нест.")
    
    await state.set_state(AddDishStates.waiting_for_photo)
    await message.answer("📸 Лутфан акс фиристед:")

@dp.message(AddDishStates.waiting_for_photo, F.photo)
async def get_photo(message: types.Message, state: FSMContext):
    await state.update_data(image=message.photo[-1].file_id)
    await state.set_state(AddDishStates.waiting_for_info)
    await message.answer("Нависед маълумот дар формат: Ном, Тавсиф, Нарх\nНамуна: Пицца, Пиццаи хушсифат, 45.00")

@dp.message(AddDishStates.waiting_for_info)
async def get_info(message: types.Message, state: FSMContext):
    if "," not in message.text:
        return await message.answer("❌ Формат нодуруст! Лутфан дар формат: Ном, Тавсиф, Нарх нависед")
    
    data = await state.get_data()
    await state.clear()
    
    parts = [p.strip() for p in message.text.split(",", 2)]
    if len(parts) < 3:
        return await message.answer("❌ Формат нодуруст! Лутфан дар формат: Ном, Тавсиф, Нарх нависед")
    
    try:
        name, desc, price_str = parts
        price = float(price_str)
        await db.add_dish(name, desc, price, data.get("image"))
        await message.answer(f"✅ {name} илова шуд!")
    except ValueError:
        await message.answer("❌ Нарх бояд адад бошад!")


@dp.message(F.text == "📋 Ҳамаи блюдаҳо")
async def list_dishes(message: types.Message):
    user = await db.get_user(message.from_user.id)
    if not user or not user["is_admin"]:
        return await message.answer("⛔ Ба шумо иҷозат нест.")
    
    dishes = await db.get_all_dishes()
    if not dishes:
        return await message.answer("Меню холӣ аст.")
    
    for dish in dishes:
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(text="✏️ Навсозӣ", callback_data=f"upd_{dish['id']}"),
                    InlineKeyboardButton(text="🗑 Несткунӣ", callback_data=f"del_{dish['id']}")
                ]
            ]
        )
        caption = f"🍽 {dish['name']}\n📝 {dish['description']}\n💵 {dish['price']} сомонӣ"
        
        if dish["image"]:
            await message.answer_photo(dish["image"], caption=caption, reply_markup=kb)
        else:
            await message.answer(caption, reply_markup=kb)

@dp.callback_query(F.data.startswith("del_"))
async def delete_dish(call: types.CallbackQuery):
    dish_id = int(call.data.split("_")[1])
    try:
        await db.delete_dish(dish_id)
        await call.answer("✅ Блюдо нест шуд!", show_alert=True)
        await call.message.delete()
    except Exception as e:
        await call.answer("❌ Хато дар несткунӣ!", show_alert=True)


@dp.callback_query(F.data.startswith("upd_"))
async def update_dish_start(call: types.CallbackQuery, state: FSMContext):
    dish_id = int(call.data.split("_")[1])
    await state.update_data(dish_id=dish_id)
    await state.set_state(UpdateDishStates.waiting_for_info)
    await call.message.answer("Лутфан маълумоти навро дар формат: Ном, Тавсиф, Нарх нависед:")

@dp.message(UpdateDishStates.waiting_for_info)
async def update_dish_info(message: types.Message, state: FSMContext):
    if "," not in message.text:
        return await message.answer("❌ Формат нодуруст! Лутфан дар формат: Ном, Тавсиф, Нарх нависед")
    
    data = await state.get_data()
    await state.clear()
    
    dish_id = data["dish_id"]
    parts = [p.strip() for p in message.text.split(",", 2)]
    if len(parts) < 3:
        return await message.answer("❌ Формат нодуруст!")
    
    try:
        name, desc, price_str = parts
        price = float(price_str)
        await db.update_dish(dish_id, name, desc, price)
        await message.answer("✅ Блюдо навсозӣ шуд!")
    except ValueError:
        await message.answer("❌ Нарх бояд адад бошад!")
    except Exception:
        await message.answer("❌ Ин ID вуҷуд надорад!")

@dp.message(F.text == "🍴 Меню")
async def show_menu(message: types.Message):
    dishes = await db.get_all_dishes()
    if not dishes:
        return await message.answer("Меню холӣ аст.")
    
    for dish in dishes:
        kb = InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="➕ Ба корзина", callback_data=f"add_{dish['id']}")]]
        )
        caption = f"🍽 {dish['name']}\n📝 {dish['description']}\n💵 {dish['price']} сомонӣ"
        
        if dish["image"]:
            await message.answer_photo(dish["image"], caption=caption, reply_markup=kb)
        else:
            await message.answer(caption, reply_markup=kb)


@dp.callback_query(F.data.startswith("add_"))
async def add_cart(call: types.CallbackQuery):
    dish_id = int(call.data.split("_")[1])
    user = await db.get_user(call.from_user.id)
    if not user:
        return await call.answer("❌ Лутфан аввал /start зер кунед!", show_alert=True)
    
    await db.add_to_cart(user["id"], dish_id)
    await call.answer("✅ Ба корзина илова шуд!")

@dp.message(F.text == "🛒 Корзина")
async def show_cart(message: types.Message):
    user = await db.get_user(message.from_user.id)
    if not user:
        return await message.answer("❌ Лутфан аввал /start зер кунед!")
    
    items = await db.get_cart(user["id"])
    if not items:
        return await message.answer("Корзина холӣ аст 🛍")
    
    total = 0
    for item in items:
        item_total = item["price"] * item["quantity"]
        total += item_total
        
        kb = InlineKeyboardMarkup(
            inline_keyboard=[[
                InlineKeyboardButton(text="➖", callback_data=f"dec_{item['id']}"),
                InlineKeyboardButton(text=f"{item['quantity']}", callback_data="quantity"),
                InlineKeyboardButton(text="➕", callback_data=f"inc_{item['id']}"),
                InlineKeyboardButton(text="❌", callback_data=f"rem_{item['id']}")
            ]]
        )
        caption = f"🍽 {item['name']}\n💵 {item['price']} × {item['quantity']} = {item_total} сомонӣ"
        
        if item.get("image"):
            await message.answer_photo(item["image"], caption=caption, reply_markup=kb)
        else:
            await message.answer(caption, reply_markup=kb)
    
    confirm_kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="✅ Тасдиқи фармоиш", callback_data="confirm_order")]]
    )
    await message.answer(f"💰 Ҷамъ: {total} сомонӣ", reply_markup=confirm_kb)


@dp.callback_query(F.data.startswith("inc_"))
async def increment_item(call: types.CallbackQuery):
    cart_id = int(call.data.split("_")[1])
    await db.update_cart_quantity(cart_id, 1)
    await call.answer("✅ Зиёд карда шуд!")
    await update_cart_message(call)

@dp.callback_query(F.data.startswith("dec_"))
async def decrement_item(call: types.CallbackQuery):
    cart_id = int(call.data.split("_")[1])
    current_quantity = await db.get_cart_item_quantity(cart_id)
    if current_quantity <= 1:
        await db.delete_cart_item(cart_id)
        await call.answer("✅ Нест шуд!")
    else:
        await db.update_cart_quantity(cart_id, -1)
        await call.answer("✅ Кам карда шуд!")
    await update_cart_message(call)

@dp.callback_query(F.data.startswith("rem_"))
async def remove_item(call: types.CallbackQuery):
    cart_id = int(call.data.split("_")[1])
    await db.delete_cart_item(cart_id)
    await call.answer("✅ Нест шуд!")
    await update_cart_message(call)

async def update_cart_message(call: types.CallbackQuery):
    try:
        await call.message.delete()
    except:
        pass
    
    user = await db.get_user(call.from_user.id)
    items = await db.get_cart(user["id"])
    
    if not items:
        await call.message.answer("Корзина холӣ аст 🛍")
        return
    
    total = 0
    for item in items:
        item_total = item["price"] * item["quantity"]
        total += item_total
        
        kb = InlineKeyboardMarkup(
            inline_keyboard=[[
                InlineKeyboardButton(text="➖", callback_data=f"dec_{item['id']}"),
                InlineKeyboardButton(text=f"{item['quantity']}", callback_data="quantity"),
                InlineKeyboardButton(text="➕", callback_data=f"inc_{item['id']}"),
                InlineKeyboardButton(text="❌", callback_data=f"rem_{item['id']}")
            ]]
        )
        caption = f"🍽 {item['name']}\n💵 {item['price']} × {item['quantity']} = {item_total} сомонӣ"
        
        if item.get("image"):
            await call.message.answer_photo(item["image"], caption=caption, reply_markup=kb)
        else:
            await call.message.answer(caption, reply_markup=kb)
    
    confirm_kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="✅ Тасдиқи фармоиш", callback_data="confirm_order")]]
    )
    await call.message.answer(f"💰 Ҷамъ: {total} сомонӣ", reply_markup=confirm_kb)


@dp.callback_query(F.data == "confirm_order")
async def confirm_order(call: types.CallbackQuery):
    user = await db.get_user(call.from_user.id)
    items = await db.get_cart(user["id"])
    
    if not items:
        return await call.answer("Корзина холӣ аст 🛍", show_alert=True)
    
    total = sum(item["price"] * item["quantity"] for item in items)
    items_list = []
    
    for item in items:
        
        dish_id = item.get("dish_id") or item.get("id") 
        
        items_list.append({
            "dish_id": dish_id,
            "name": item["name"],
            "price": float(item["price"]),  
            "quantity": item["quantity"]
        })
    
    order_id = await db.create_order(user["id"], items_list, total)
    await db.clear_cart(user["id"])
    
    order_text = f"🧾 **Фармоиши нав №{order_id}**\n\n"
    for item in items_list:
        order_text += f"🍽 {item['name']}\n"
        order_text += f"   {item['price']} × {item['quantity']} = {item['price'] * item['quantity']} сомонӣ\n\n"
    
    order_text += f"💰 **Ҷамъ: {total} сомонӣ**\n\n"
    order_text += f"👤 **Клиент:** {user['firstname']} {user['lastname']}\n"
    order_text += f"🆔 **ID:** {user['telegram_id']}\n"
    order_text += f"📌 **Статус:** Нав"
    
    admins = await db.get_admins()
    for admin in admins:
        try:
            await bot.send_message(admin["telegram_id"], order_text, parse_mode="Markdown")
        except:
            continue
    
    await call.answer("✅ Фармоиш тасдиқ шуд!", show_alert=True)
    await call.message.edit_text("🙏 Ташаккур! Фармоиши шумо қабул шуд ва дар ҳоли кор аст.")

def parse_order_items(items_str):
    """Парсинг кардани маълумоти фармоиш аз JSON ё eval"""
    try:
        if isinstance(items_str, str):
            return json.loads(items_str)
        else:
            return items_str
    except json.JSONDecodeError:
        try:
            def decimal_to_float(obj):
                if isinstance(obj, Decimal):
                    return float(obj)
                elif isinstance(obj, list):
                    return [decimal_to_float(item) for item in obj]
                elif isinstance(obj, dict):
                    return {k: decimal_to_float(v) for k, v in obj.items()}
                return obj
            
            items = eval(items_str)
            return decimal_to_float(items)
        except:
            return []

@dp.message(F.text == "📦 Фармоишҳо")
async def show_orders(message: types.Message):
    user = await db.get_user(message.from_user.id)
    if not user or not user["is_admin"]:
        return await message.answer("⛔ Ба шумо иҷозат нест.")
    
    orders = await db.get_orders()
    if not orders:
        return await message.answer("Ҳеҷ фармоиш вуҷуд надорад.")
    
    for order in orders:
        items = parse_order_items(order["items"])
        
        if 'total_price' in order:
            total_price = order['total_price']
        else:
            
            total_price = 0
            for item in items:
                price = float(item['price']) if isinstance(item['price'], Decimal) else item['price']
                quantity = item['quantity']
                total_price += price * quantity
        
        order_text = f"🧾 **Фармоиш №{order['id']}**\n\n"
        for item in items:
            price = float(item['price']) if isinstance(item['price'], Decimal) else item['price']
            quantity = item['quantity']
            total_price_item = price * quantity
            
            order_text += f"🍽 {item['name']}\n"
            order_text += f"   {price} × {quantity} = {total_price_item} сомонӣ\n\n"
        
        order_text += f"💰 **Ҷамъ: {total_price} сомонӣ**\n\n"
        order_text += f"👤 **User ID:** {order['user_id']}\n"
        order_text += f"📌 **Статус:** {order['status']}\n"
        
        
        if 'created_at' in order:
            order_text += f"🕐 **Сана:** {order['created_at']}"
        
        kb = InlineKeyboardMarkup(
            inline_keyboard=[[
                InlineKeyboardButton(text="🟢 Дар кор", callback_data=f"status_{order['id']}_inprogress"),
                InlineKeyboardButton(text="✅ Анҷом", callback_data=f"status_{order['id']}_done")
            ]]
        )
        
        await message.answer(order_text, reply_markup=kb)


@dp.callback_query(F.data.startswith("status_"))
async def change_order_status(call: types.CallbackQuery):
    parts = call.data.split("_")
    if len(parts) < 3:
        return await call.answer("❌ Хато дар маълумот!", show_alert=True)
    
    order_id = int(parts[1])
    new_status = parts[2]
    
    await db.update_order_status(order_id, new_status)
    await call.answer(f"✅ Статус тағйир ёфт: {new_status}")
    await call.message.delete()

async def main():
    await db.connect()
    await db.create_tables()
    print("✅ Бот оғоз шуд!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())