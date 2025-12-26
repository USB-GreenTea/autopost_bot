import asyncio
import logging
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton
from config import TOKEN_BOT

# Импортируем функции из вашего проекта
from csv_manager import get_processing_stats

# Клавиатура
def main_menu():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Статистика")]
        ],
        resize_keyboard=True
    )

# Обработчики
users = {}

async def start_handler(message: types.Message):
    user_id = message.from_user.id
    if user_id not in users:
        users[user_id] = {'name': message.from_user.first_name, 'balance': 0}
    await message.answer("Старт", reply_markup=main_menu())

async def catalog_handler(message: types.Message):
    # Получаем данные из вашего проекта

    
    await message.answer(f"Статистика:\n\n{get_processing_stats}")
    
    # # Показываем все группы
    # if all_groups:
    #     groups_list = "\n".join(list(all_groups))
    #     await message.answer(f"Все группы:\n{groups_list}")
    # else:
    #     await message.answer("Нет групп в файле")
    
    # # Показываем отработанные группы
    # if worked_groups:
    #     worked_list = "\n".join(list(worked_groups))
    #     await message.answer(f"Отработанные группы:\n{worked_list}")
    
    # # Показываем оставшиеся группы
    # if remaining_groups:
    #     remaining_list = "\n".join(list(remaining_groups))
    #     await message.answer(f"Оставшиеся группы:\n{remaining_list}")

def register_handlers(dp: Dispatcher):
    dp.message.register(start_handler, Command("start"))
    dp.message.register(catalog_handler, F.text == "Статистика")

# Основная функция
async def start_bot():
    logging.basicConfig(level=logging.ERROR)
    bot = Bot(token=TOKEN_BOT)
    dp = Dispatcher()
    register_handlers(dp)

    print("Бот запущен")
    
    # Предварительная загрузка данных при старте
    all_groups = get_all_groups()
    worked_groups = get_worked_groups()
    remaining_groups = get_remaining_groups()
    
    print(f"Предварительно загружено: {len(all_groups)} всех групп, {len(worked_groups)} отработанных, {len(remaining_groups)} оставшихся")

    try:
        await dp.start_polling(bot)
    except Exception as e:
        print(f"Ошибка при запуске бота: {e}")
    finally:
        await bot.session.close()

if __name__ == '__main__':
    asyncio.run(start_bot())