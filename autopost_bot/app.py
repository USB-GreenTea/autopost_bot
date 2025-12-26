#!/usr/bin/env python3
import asyncio
import hashlib
import json
import logging
import os
import sys
import re
import random
from datetime import datetime
from typing import Dict, List, Optional, Any

import aiohttp
import yaml
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery
from aiogram.exceptions import TelegramBadRequest
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

# Настройка логирования
logging.basicConfig(
    level=logging.ERROR,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('logs/app.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class Config:
    def __init__(self, config_path: str = "config.yaml"):
        self.config_path = config_path
        self.data = {}
        self.load_config()
    
    def load_config(self):
        try:
            with open(self.config_path, 'r', encoding='utf-8') as f:
                self.data = yaml.safe_load(f)
            logger.info("✅ Конфигурация загружена")
        except Exception as e:
            logger.error(f"❌ Ошибка загрузки конфигурации: {e}")
            sys.exit(1)
    
    @property
    def perplexity_api_key(self) -> str:
        return self.data['perplexity']['api_key']
    
    @property
    def perplexity_model(self) -> str:
        return self.data.get('perplexity', {}).get('model', 'sonar-reasoning')
    
    @property
    def telegram_bot_token(self) -> str:
        return self.data['telegram']['bot_token']
    
    @property
    def telegram_channel_id(self) -> str:
        return self.data['telegram']['channel_id']
    
    @property
    def admin_user_ids(self) -> List[int]:
        try:
            return self.data['telegram']['admin_user_ids']
        except KeyError:
            return []
    
    @property
    def schedule_times(self) -> List[str]:
        return self.data['schedule']['times']
    
    @property
    def timezone(self) -> str:
        return self.data['schedule']['timezone']
    
    def update_schedule(self, new_times: List[str]) -> bool:
        """Обновляет расписание в конфиге"""
        try:
            self.data['schedule']['times'] = new_times
            self.save_config()
            logger.info(f"✅ Расписание обновлено: {new_times}")
            return True
        except Exception as e:
            logger.error(f"❌ Ошибка обновления расписания: {e}")
            return False
    
    def save_config(self):
        """Сохраняет конфигурацию в файл"""
        try:
            with open(self.config_path, 'w', encoding='utf-8') as f:
                yaml.dump(self.data, f, default_flow_style=False, allow_unicode=True, indent=2)
            logger.info("✅ Конфигурация сохранена")
        except Exception as e:
            logger.error(f"❌ Ошибка сохранения конфигурации: {e}")

class PromptManager:
    def __init__(self, prompt_path: str = "prompt.txt"):
        self.prompt_path = prompt_path
    
    def get_prompt(self) -> str:
        """Получает текущий промпт"""
        try:
            with open(self.prompt_path, 'r', encoding='utf-8') as f:
                content = f.read().strip()
            
            logger.info(f"✅ Промпт загружен ({len(content)} символов)")
            return content
        except Exception as e:
            logger.error(f"❌ Ошибка чтения промпта: {e}")
            return ""
    
    def set_prompt(self, new_prompt: str) -> bool:
        """Устанавливает новый промпт"""
        try:
            with open(self.prompt_path, 'w', encoding='utf-8') as f:
                f.write(new_prompt)
            
            logger.info("✅ Промпт обновлен")
            return True
        except Exception as e:
            logger.error(f"❌ Ошибка записи промпта: {e}")
            return False

class HashStorage:
    def __init__(self, storage_path: str = "posted_hashes.json"):
        self.storage_path = storage_path
        self.hashes = set()
        self.load_hashes()
    
    def load_hashes(self):
        """Загрузка хешей"""
        try:
            if not os.path.exists(self.storage_path):
                self.hashes = set()
                self.save_hashes()
                return

            with open(self.storage_path, 'rb') as f:
                raw_content = f.read()
            
            if raw_content.startswith(b'\xef\xbb\xbf'):
                raw_content = raw_content[3:]
            
            content = raw_content.decode('utf-8')
            data = json.loads(content)
            self.hashes = set(data.get('hashes', []))
            logger.info(f"✅ Загружено {len(self.hashes)} хешей")
            
        except Exception as e:
            logger.error(f"❌ Ошибка загрузки хешей: {e}")
            self.hashes = set()
            self.save_hashes()
    
    def save_hashes(self):
        try:
            data = {
                'hashes': list(self.hashes),
                'last_cleanup': datetime.now().strftime('%Y-%m-%d')
            }
            with open(self.storage_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.error(f"❌ Ошибка сохранения хешей: {e}")
    
    def add_hash(self, content_hash: str):
        """Добавляет хеш"""
        self.hashes.add(content_hash)
        self.save_hashes()
        logger.info(f"✅ Хеш добавлен: {content_hash[:8]}...")
    
    def is_duplicate(self, content_hash: str) -> bool:
        """Проверяет дубликаты"""
        return content_hash in self.hashes
    
    def clear_history(self):
        """Очищает историю постов"""
        self.hashes = set()
        self.save_hashes()
        logger.info("✅ История постов очищена")

class PerplexityService:
    def __init__(self, api_key: str, model: str = "sonar-reasoning"):
        self.api_key = api_key
        self.model = model
        self.base_url = "https://api.perplexity.ai"
    
    async def get_post(self, prompt: str) -> Optional[str]:
        """Получение поста от Perplexity API"""
        
        try:
            logger.info(f"🔄 Запрос к Perplexity API (модель: {self.model})...")
            
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"
            }
            
            payload = {
                "model": self.model,
                "messages": [
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                "max_tokens": 3500,
                "temperature": 0.8
            }
            
            timeout = aiohttp.ClientTimeout(total=120, connect=20, sock_read=60)
            
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(
                    f"{self.base_url}/chat/completions",
                    headers=headers,
                    json=payload
                ) as response:
                    if response.status == 200:
                        data = await response.json()
                        content = data['choices'][0]['message']['content']
                        logger.info(f"✅ Пост получен ({len(content)} символов)")
                        return content
                    else:
                        error_text = await response.text()
                        logger.error(f"❌ Perplexity API error: {response.status} - {error_text}")
                        return None
                        
        except asyncio.TimeoutError:
            logger.error(f"❌ Timeout при запросе")
            return None
        except Exception as e:
            logger.error(f"❌ Ошибка Perplexity: {e}")
            return None

class TelegramService:
    def __init__(self, bot_token: str, channel_id: str):
        self.bot_token = bot_token
        self.channel_id = channel_id
    
    async def send_post(self, post_content: str) -> bool:
        try:
            bot = Bot(token=self.bot_token)
            
            logger.info(f"📨 Отправка поста в канал {self.channel_id}")
            
            await bot.send_message(
                chat_id=self.channel_id,
                text=post_content,
                parse_mode='Markdown',
                disable_web_page_preview=True
            )
            
            await bot.close()
            logger.info("✅ Пост отправлен в Telegram")
            return True
            
        except Exception as e:
            logger.error(f"❌ Ошибка отправки в Telegram: {e}")
            return False

class AdminBot:
    def __init__(self, token: str, admin_user_ids: List[int], autoposter: 'AutoPoster'):
        self.bot = Bot(token=token)
        self.dp = Dispatcher()
        self.admin_user_ids = admin_user_ids
        self.autoposter = autoposter
        
        # Состояния для ожидания ввода
        self.waiting_for_prompt = {}
        self.waiting_for_schedule = {}
        self.waiting_for_single_time = {}
        
        # Регистрация команд
        self.dp.message.register(self.cmd_start, Command("start"))
        self.dp.message.register(self.cmd_help, Command("help"))
        self.dp.message.register(self.cmd_status, Command("status"))
        self.dp.message.register(self.cmd_stats, Command("stats"))
        self.dp.message.register(self.cmd_post, Command("post"))
        self.dp.message.register(self.cmd_prompt, Command("prompt"))
        self.dp.message.register(self.cmd_schedule, Command("schedule"))
        self.dp.message.register(self.cmd_clear, Command("clear"))
        
        # Регистрация обработчика текстовых сообщений
        self.dp.message.register(self.handle_text_message)
        
        # Регистрация callback handlers
        self.dp.callback_query.register(self.handle_callback)
    
    def get_main_keyboard(self):
        """Основная клавиатура админ-панели"""
        keyboard = [
            [
                InlineKeyboardButton(text="📊 Статистика", callback_data="stats"),
                InlineKeyboardButton(text="🧪 Тест публикации", callback_data="test_post")
            ],
            [
                InlineKeyboardButton(text="📝 Промпт", callback_data="prompt_menu"),
                InlineKeyboardButton(text="🕐 Расписание", callback_data="schedule_menu")
            ],
            [
                InlineKeyboardButton(text="🧹 Очистить историю", callback_data="clear_history"),
                InlineKeyboardButton(text="🚀 Создать пост", callback_data="create_post")
            ]
        ]
        return InlineKeyboardMarkup(inline_keyboard=keyboard)
    
    def get_prompt_keyboard(self):
        """Клавиатура для управления промптом"""
        keyboard = [
            [
                InlineKeyboardButton(text="👁️ Показать промпт", callback_data="show_prompt"),
                InlineKeyboardButton(text="✏️ Изменить промпт", callback_data="change_prompt")
            ],
            [
                InlineKeyboardButton(text="🔙 Назад", callback_data="main_menu")
            ]
        ]
        return InlineKeyboardMarkup(inline_keyboard=keyboard)
    
    def get_schedule_keyboard(self):
        """Клавиатура для управления расписанием"""
        keyboard = [
            [
                InlineKeyboardButton(text="📅 Показать расписание", callback_data="show_schedule"),
                InlineKeyboardButton(text="✏️ Изменить расписани", callback_data="change_schedule")
            ],
            [
                InlineKeyboardButton(text="➕ Добавить время", callback_data="add_schedule_time"),
                InlineKeyboardButton(text="➖ Удалить время", callback_data="remove_schedule_time")
            ],
            [
                InlineKeyboardButton(text="🔙 Назад", callback_data="main_menu")
            ]
        ]
        return InlineKeyboardMarkup(inline_keyboard=keyboard)
    
    def get_schedule_edit_keyboard(self):
        """Клавиатура для редактирования конкретного времени"""
        keyboard = []
        current_times = self.autoposter.config.schedule_times
        
        for time in current_times:
            keyboard.append([
                InlineKeyboardButton(
                    text=f"❌ Удалить {time}", 
                    callback_data=f"remove_time_{time}"
                )
            ])
        
        keyboard.append([
            InlineKeyboardButton(text="➕ Добавить новое время", callback_data="add_new_time"),
            InlineKeyboardButton(text="🔙 Назад", callback_data="schedule_menu")
        ])
        
        return InlineKeyboardMarkup(inline_keyboard=keyboard)
    
    def get_confirmation_keyboard(self, action: str):
        """Клавиатура подтверждения для опасных действий"""
        keyboard = [
            [
                InlineKeyboardButton(text="✅ Да", callback_data=f"confirm_{action}"),
                InlineKeyboardButton(text="❌ Нет", callback_data="cancel_action")
            ]
        ]
        return InlineKeyboardMarkup(inline_keyboard=keyboard)
    
    async def check_access(self, user_id: int) -> bool:
        return user_id in self.admin_user_ids
    
    async def cmd_start(self, message: Message):
        if not await self.check_access(message.from_user.id):
            await message.answer("❌ Доступ запрещен. Ваш ID: " + str(message.from_user.id))
            return
        
        await message.answer(
            f"🤖 *Добро пожаловать в панель управления Ciologia!*\n\n"
            f"*Ваш ID:* `{message.from_user.id}`\n"
            f"*Канал:* {self.autoposter.config.telegram_channel_id}\n"
            f"*Администраторов:* {len(self.admin_user_ids)}\n\n"
            f"Выберите действие в меню ниже:",
            parse_mode='Markdown',
            reply_markup=self.get_main_keyboard()
        )
    
    async def cmd_help(self, message: Message):
        if not await self.check_access(message.from_user.id):
            return
        
        help_text = """
📚 *Справка по командам:*

*/start* - Главное меню
*/status* - Статус системы
*/stats* - Статистика
*/post* - Создать новый пост
*/prompt* - Управление промптом
*/schedule* - Управление расписанием
*/clear* - Очистить историю

*Управление через меню:*
• 📊 Статистика - Показать статистику
• 🧪 Тест публикации - Отправить тестовый пост
• 📝 Промпт - Показать/изменить промпт
• 🕐 Расписание - Настроить время публикаций
• 🧹 Очистить историю - Удалить историю постов
• 🚀 Создать пост - Создать новый пост
        """
        
        await message.answer(help_text, parse_mode='Markdown')
    
    async def cmd_status(self, message: Message):
        if not await self.check_access(message.from_user.id):
            return
        
        current_prompt = self.autoposter.prompt_manager.get_prompt()
        hashes_count = len(self.autoposter.hash_storage.hashes)
        
        status_text = (
            "📊 *Статус системы*\n\n"
            f"• Длина промпта: {len(current_prompt)} символов\n"
            f"• Опубликовано постов: {hashes_count}\n"
            f"• Модель Perplexity: `{self.autoposter.config.perplexity_model}`\n"
            f"• Расписание: {', '.join(self.autoposter.config.schedule_times)}\n"
            f"• Время работы: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
            f"• Статус: 🟢 Активен"
        )
        
        await message.answer(status_text, parse_mode='Markdown', reply_markup=self.get_main_keyboard())
    
    async def cmd_stats(self, message: Message):
        if not await self.check_access(message.from_user.id):
            return
        
        hashes_count = len(self.autoposter.hash_storage.hashes)
        
        stats_text = (
            "📈 *Статистика системы*\n\n"
            f"• Всего опубликовано: {hashes_count} постов\n"
            f"• Последнее обновление: {datetime.now().strftime('%H:%M:%S')}"
        )
        
        await message.answer(stats_text, parse_mode='Markdown', reply_markup=self.get_main_keyboard())
    
    async def cmd_post(self, message: Message):
        if not await self.check_access(message.from_user.id):
            return
        
        await message.answer("🔄 Создание нового поста...", reply_markup=self.get_main_keyboard())
        success = await self.autoposter.generate_and_post()
        
        if success:
            await message.answer("✅ Пост создан и опубликован успешно", reply_markup=self.get_main_keyboard())
        else:
            await message.answer("❌ Ошибка при создании поста", reply_markup=self.get_main_keyboard())
    
    async def cmd_prompt(self, message: Message):
        if not await self.check_access(message.from_user.id):
            return
        
        await message.answer("📝 *Управление промптом*", 
                           parse_mode='Markdown',
                           reply_markup=self.get_prompt_keyboard())
    
    async def cmd_schedule(self, message: Message):
        if not await self.check_access(message.from_user.id):
            return
        
        await message.answer("🕐 *Управление расписанием*", 
                           parse_mode='Markdown',
                           reply_markup=self.get_schedule_keyboard())
    
    async def cmd_clear(self, message: Message):
        if not await self.check_access(message.from_user.id):
            return
        
        hashes_count = len(self.autoposter.hash_storage.hashes)
        
        await message.answer(
            f"🧹 *Очистка истории*\n\n"
            f"Будет удалено {hashes_count} записей.\n"
            f"❌ *Это действие необратимо!*\n"
            f"Вы уверены?",
            parse_mode='Markdown',
            reply_markup=self.get_confirmation_keyboard("clear_history")
        )
    
    async def handle_text_message(self, message: Message):
        """Обработчик текстовых сообщений (для состояний ожидания)"""
        if not await self.check_access(message.from_user.id):
            return
        
        user_id = message.from_user.id
        text = message.text.strip()
        
        # Обработка промпта
        if user_id in self.waiting_for_prompt:
            if text.lower() == '/cancel':
                del self.waiting_for_prompt[user_id]
                await message.answer("❌ Изменение промпта отменено", reply_markup=self.get_main_keyboard())
                return
            
            if self.autoposter.prompt_manager.set_prompt(text):
                del self.waiting_for_prompt[user_id]
                await message.answer(
                    "✅ Промпт успешно обновлен!",
                    reply_markup=self.get_main_keyboard()
                )
            else:
                await message.answer("❌ Ошибка при обновлении промпта")
            return
        
        # Обработка полного расписания
        if user_id in self.waiting_for_schedule:
            if text.lower() == '/cancel':
                del self.waiting_for_schedule[user_id]
                await message.answer("❌ Изменение расписания отменено", reply_markup=self.get_main_keyboard())
                return
            
            # Проверяем формат времени
            time_strings = text.split()
            invalid_times = []
            valid_times = []
            
            for time_str in time_strings:
                if re.match(r'^([01]?[0-9]|2[0-3]):([0-5][0-9])$', time_str):
                    valid_times.append(time_str)
                else:
                    invalid_times.append(time_str)
            
            if invalid_times:
                await message.answer(
                    f"❌ Неверный формат времени: {', '.join(invalid_times)}\n"
                    f"Используйте формат HH:MM (например, 09:00 или 14:30)\n"
                    f"Попробуйте снова или отправьте /cancel для отмены."
                )
                return
            
            if not valid_times:
                await message.answer(
                    "❌ Не указано ни одного корректного времени\n"
                    "Попробуйте снова или отправьте /cancel для отмены."
                )
                return
            
            # Обновляем расписание
            success = await self.autoposter.update_schedule(valid_times)
            del self.waiting_for_schedule[user_id]
            
            if success:
                await message.answer(
                    f"✅ Расписание успешно обновлено!\n"
                    f"Новое расписание: {', '.join(valid_times)}",
                    reply_markup=self.get_main_keyboard()
                )
            else:
                await message.answer(
                    "❌ Ошибка при обновлении расписания",
                    reply_markup=self.get_main_keyboard()
                )
            return
        
        # Обработка добавления одного времени
        if user_id in self.waiting_for_single_time:
            if text.lower() == '/cancel':
                del self.waiting_for_single_time[user_id]
                await message.answer("❌ Добавление времени отменено", reply_markup=self.get_main_keyboard())
                return
            
            # Проверяем формат времени
            if re.match(r'^([01]?[0-9]|2[0-3]):([0-5][0-9])$', text):
                current_times = self.autoposter.config.schedule_times
                if text in current_times:
                    await message.answer(
                        f"⚠️ Время `{text}` уже есть в расписании\n"
                        "Попробуйте другое время или отправьте /cancel для отмены."
                    )
                    return
                
                new_times = current_times + [text]
                new_times.sort()  # Сортируем для удобства
                
                success = await self.autoposter.update_schedule(new_times)
                del self.waiting_for_single_time[user_id]
                
                if success:
                    await message.answer(
                        f"✅ Время `{text}` успешно добавлено в расписание!\n"
                        f"Новое расписание: {', '.join(new_times)}",
                        reply_markup=self.get_main_keyboard()
                    )
                else:
                    await message.answer("❌ Ошибка при обновлении расписания")
            else:
                await message.answer(
                    f"❌ Неверный формат времени: {text}\n"
                    f"Используйте формат HH:MM (например, 09:00 или 14:30)\n"
                    f"Попробуйте снова или отправьте /cancel для отмены."
                )
            return
    
    async def handle_callback(self, callback_query: CallbackQuery):
        """Обработчик callback запросов"""
        if not await self.check_access(callback_query.from_user.id):
            try:
                await callback_query.answer("❌ Доступ запрещен")
            except:
                pass
            return
        
        data = callback_query.data
        
        try:
            await callback_query.answer()
            
            if data == "main_menu":
                await self.show_main_menu(callback_query)
            elif data == "stats":
                await self.show_stats(callback_query)
            elif data == "test_post":
                await self.test_post(callback_query)
            elif data == "prompt_menu":
                await self.show_prompt_menu(callback_query)
            elif data == "schedule_menu":
                await self.show_schedule_menu(callback_query)
            elif data == "clear_history":
                await self.request_clear_confirmation(callback_query)
            elif data == "create_post":
                await self.create_post(callback_query)
            elif data == "show_prompt":
                await self.show_prompt(callback_query)
            elif data == "change_prompt":
                await self.request_new_prompt(callback_query)
            elif data == "show_schedule":
                await self.show_schedule(callback_query)
            elif data == "change_schedule":
                await self.request_new_schedule(callback_query)
            elif data == "add_schedule_time":
                await self.request_add_schedule_time(callback_query)
            elif data == "remove_schedule_time":
                await self.show_schedule_edit(callback_query)
            elif data == "add_new_time":
                await self.request_add_single_time(callback_query)
            elif data.startswith("remove_time_"):
                time_to_remove = data.replace("remove_time_", "")
                await self.remove_schedule_time(callback_query, time_to_remove)
            elif data.startswith("confirm_"):
                await self.handle_confirmation(callback_query, data)
            elif data == "cancel_action":
                await self.cancel_action(callback_query)
            else:
                try:
                    await callback_query.answer("⚠️ Функция в разработке")
                except:
                    pass
        
        except Exception as e:
            logger.error(f"❌ Ошибка в обработке callback: {e}")
            try:
                await callback_query.message.edit_text(
                    "❌ Произошла ошибка при обработке запроса",
                    reply_markup=self.get_main_keyboard()
                )
            except:
                pass
    
    async def show_main_menu(self, callback_query: CallbackQuery):
        await callback_query.message.edit_text(
            "🤖 *Панель управления Ciologia*\n\nВыберите действие:",
            parse_mode='Markdown',
            reply_markup=self.get_main_keyboard()
        )
    
    async def show_stats(self, callback_query: CallbackQuery):
        hashes_count = len(self.autoposter.hash_storage.hashes)
        
        stats_text = (
            "📈 *Статистика системы*\n\n"
            f"• Всего опубликовано: {hashes_count} постов\n"
            f"• Расписание: {', '.join(self.autoposter.config.schedule_times)}\n"
            f"• Модель: {self.autoposter.config.perplexity_model}\n"
            f"• Канал: {self.autoposter.config.telegram_channel_id}\n"
            f"• Время работы: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
        )
        
        await callback_query.message.edit_text(
            stats_text,
            parse_mode='Markdown',
            reply_markup=self.get_main_keyboard()
        )
    
    async def test_post(self, callback_query: CallbackQuery):
        try:
            await callback_query.message.edit_text("🔄 Тестовая публикация...")
            success = await self.autoposter.generate_and_post()
            
            if success:
                await callback_query.message.edit_text(
                    "✅ Тестовая публикация завершена успешно",
                    reply_markup=self.get_main_keyboard()
                )
            else:
                await callback_query.message.edit_text(
                    "❌ Ошибка при тестовой публикации",
                    reply_markup=self.get_main_keyboard()
                )
        except Exception as e:
            logger.error(f"❌ Ошибка в тестовой публикации: {e}")
            try:
                await callback_query.message.edit_text(
                    "❌ Произошла ошибка при тестовой публикации",
                    reply_markup=self.get_main_keyboard()
                )
            except:
                pass
    
    async def create_post(self, callback_query: CallbackQuery):
        try:
            await callback_query.message.edit_text("🔄 Создание нового поста...")
            success = await self.autoposter.generate_and_post()
            
            if success:
                await callback_query.message.edit_text(
                    "✅ Пост создан и опубликован успешно",
                    reply_markup=self.get_main_keyboard()
                )
            else:
                await callback_query.message.edit_text(
                    "❌ Ошибка при создании поста",
                    reply_markup=self.get_main_keyboard()
                )
        except Exception as e:
            logger.error(f"❌ Ошибка при создании поста: {e}")
            try:
                await callback_query.message.edit_text(
                    "❌ Произошла ошибка при создании поста",
                    reply_markup=self.get_main_keyboard()
                )
            except:
                pass
    
    async def show_prompt_menu(self, callback_query: CallbackQuery):
        await callback_query.message.edit_text(
            "📝 *Управление промптом*",
            parse_mode='Markdown',
            reply_markup=self.get_prompt_keyboard()
        )
    
    async def show_schedule_menu(self, callback_query: CallbackQuery):
        await callback_query.message.edit_text(
            "🕐 *Управление расписанием*",
            parse_mode='Markdown',
            reply_markup=self.get_schedule_keyboard()
        )
    
    async def show_prompt(self, callback_query: CallbackQuery):
        current_prompt = self.autoposter.prompt_manager.get_prompt()
        prompt_preview = current_prompt[:300] + "..." if len(current_prompt) > 300 else current_prompt
        
        await callback_query.message.edit_text(
            f"📝 *Текущий промпт:*\n\n`{prompt_preview}`\n\n"
            f"*Длина:* {len(current_prompt)} символов",
            parse_mode='Markdown',
            reply_markup=self.get_prompt_keyboard()
        )
    
    async def request_new_prompt(self, callback_query: CallbackQuery):
        """Запрос нового промпта"""
        await callback_query.message.edit_text(
            "✏️ *Введите новый промпт:*\n\n"
            "Отправьте текст нового промпта следующим сообщением.\n"
            "Или отправьте /cancel для отмены.",
            parse_mode='Markdown'
        )
        self.waiting_for_prompt[callback_query.from_user.id] = True
    
    async def show_schedule(self, callback_query: CallbackQuery):
        """Показывает текущее расписание"""
        current_times = self.autoposter.config.schedule_times
        
        schedule_text = "🕐 *Текущее расписание:*\n"
        for i, time_str in enumerate(current_times, 1):
            schedule_text += f"{i}. `{time_str}`\n"
        
        schedule_text += f"\n*Всего публикаций в день:* {len(current_times)}"
        
        await callback_query.message.edit_text(
            schedule_text,
            parse_mode='Markdown',
            reply_markup=self.get_schedule_keyboard()
        )
    
    async def request_new_schedule(self, callback_query: CallbackQuery):
        """Запрос нового расписания"""
        await callback_query.message.edit_text(
            "✏️ *Введите новое расписание:*\n\n"
            "Формат: время через пробел\n"
            "Пример: `09:00 12:00 15:00 18:00 21:00`\n\n"
            "Отправьте новое расписание следующим сообщением.\n"
            "Или отправьте /cancel для отмены.",
            parse_mode='Markdown'
        )
        self.waiting_for_schedule[callback_query.from_user.id] = True
    
    async def request_add_schedule_time(self, callback_query: CallbackQuery):
        """Запрос добавления одного времени"""
        await callback_query.message.edit_text(
            "➕ *Добавление времени в расписание:*\n\n"
            "Введите время в формате HH:MM\n"
            "Пример: `22:30`\n\n"
            "Отправьте время следующим сообщением.\n"
            "Или отправьте /cancel для отмены.",
            parse_mode='Markdown'
        )
        self.waiting_for_single_time[callback_query.from_user.id] = True
    
    async def request_add_single_time(self, callback_query: CallbackQuery):
        """Запрос добавления одного времени (альтернативный)"""
        await self.request_add_schedule_time(callback_query)
    
    async def show_schedule_edit(self, callback_query: CallbackQuery):
        """Показывает интерфейс редактирования расписания"""
        current_times = self.autoposter.config.schedule_times
        
        schedule_text = "🕐 *Текущее расписание:*\n"
        for i, time_str in enumerate(current_times, 1):
            schedule_text += f"{i}. `{time_str}`\n"
        
        schedule_text += f"\n*Всего публикаций в день:* {len(current_times)}"
        
        await callback_query.message.edit_text(
            schedule_text,
            parse_mode='Markdown',
            reply_markup=self.get_schedule_edit_keyboard()
        )
    
    async def remove_schedule_time(self, callback_query: CallbackQuery, time_to_remove: str):
        """Удаляет время из расписания"""
        current_times = self.autoposter.config.schedule_times
        
        if time_to_remove in current_times:
            new_times = [t for t in current_times if t != time_to_remove]
            
            if not new_times:
                await callback_query.message.edit_text(
                    "❌ Нельзя удалить все времена из расписания!",
                    reply_markup=self.get_schedule_keyboard()
                )
                return
            
            success = await self.autoposter.update_schedule(new_times)
            if success:
                await callback_query.message.edit_text(
                    f"✅ Время `{time_to_remove}` удалено из расписания\n"
                    f"Новое расписание: {', '.join(new_times)}",
                    parse_mode='Markdown',
                    reply_markup=self.get_schedule_keyboard()
                )
            else:
                await callback_query.message.edit_text(
                    "❌ Ошибка при обновлении расписания",
                    reply_markup=self.get_schedule_keyboard()
                )
        else:
            await callback_query.message.edit_text(
                f"❌ Время `{time_to_remove}` не найдено в расписании",
                parse_mode='Markdown',
                reply_markup=self.get_schedule_keyboard()
            )
    
    async def request_clear_confirmation(self, callback_query: CallbackQuery):
        hashes_count = len(self.autoposter.hash_storage.hashes)
        
        await callback_query.message.edit_text(
            f"🧹 *Очистка истории*\n\n"
            f"Будет удалено:\n"
            f"• {hashes_count} записей постов\n\n"
            f"❌ *Это действие необратимо!*\n"
            f"Вы уверены?",
            parse_mode='Markdown',
            reply_markup=self.get_confirmation_keyboard("clear_history")
        )
    
    async def handle_confirmation(self, callback_query: CallbackQuery, action: str):
        if action == "confirm_clear_history":
            old_hashes = len(self.autoposter.hash_storage.hashes)
            self.autoposter.hash_storage.clear_history()
            
            await callback_query.message.edit_text(
                f"✅ История очищена!\n\n"
                f"Удалено:\n"
                f"• {old_hashes} записей",
                reply_markup=self.get_main_keyboard()
            )
    
    async def cancel_action(self, callback_query: CallbackQuery):
        await callback_query.message.edit_text(
            "❌ Действие отменено",
            reply_markup=self.get_main_keyboard()
        )

class AutoPoster:
    def __init__(self):
        self.config = Config()
        self.prompt_manager = PromptManager()
        self.hash_storage = HashStorage()
        self.perplexity_service = PerplexityService(
            api_key=self.config.perplexity_api_key,
            model=self.config.perplexity_model
        )
        self.telegram_service = TelegramService(
            bot_token=self.config.telegram_bot_token,
            channel_id=self.config.telegram_channel_id
        )
        
        self.scheduler = AsyncIOScheduler(timezone=self.config.timezone)
        
        self.admin_bot = AdminBot(
            token=self.config.telegram_bot_token,
            admin_user_ids=self.config.admin_user_ids,
            autoposter=self
        )
    
    def generate_content_hash(self, content: str) -> str:
        return hashlib.md5(content.encode('utf-8')).hexdigest()
    
    async def generate_and_post(self) -> bool:
        """Генерирует и публикует пост"""
        
        prompt = self.prompt_manager.get_prompt()
        if not prompt:
            logger.error("❌ Промпт пустой")
            return False
        
        post_content = await self.perplexity_service.get_post(prompt)
        if not post_content:
            logger.error("❌ Не удалось получить контент")
            return False
        
        content_hash = self.generate_content_hash(post_content)
        
        if self.hash_storage.is_duplicate(content_hash):
            logger.warning("⚠️ Дубликат контента, пропускаем")
            return False
        
        success = await self.telegram_service.send_post(post_content)
        if success:
            self.hash_storage.add_hash(content_hash)
            return True
        else:
            return False
    
    async def update_schedule(self, new_times: List[str]) -> bool:
        """Обновляет расписание"""
        
        success = self.config.update_schedule(new_times)
        if success:
            await self.restart_scheduler()
        return success
    
    def schedule_jobs(self):
        """Планирует задачи по расписанию"""
        
        self.scheduler.remove_all_jobs()
        
        for time_str in self.config.schedule_times:
            hour, minute = map(int, time_str.split(':'))
            
            trigger = CronTrigger(
                hour=hour,
                minute=minute,
                timezone=self.config.timezone
            )
            
            self.scheduler.add_job(
                self.generate_and_post,
                trigger=trigger,
                id=f'post_{time_str}',
                name=f'Post at {time_str}',
                replace_existing=True
            )
            
            logger.info(f"✅ Задача добавлена: {time_str}")
    
    async def restart_scheduler(self):
        """Перезапускает планировщик"""
        self.scheduler.shutdown(wait=False)
        self.schedule_jobs()
        self.scheduler.start()
        logger.info("✅ Планировщик перезапущен")
    
    def run_scheduler(self):
        """Запускает планировщик"""
        self.schedule_jobs()
        self.scheduler.start()
        logger.info("✅ Планировщик запущен")
    
    async def run_admin_bot(self):
        """Запускает админ-бота"""
        logger.info("🤖 Запуск админ-бота...")
        await self.admin_bot.dp.start_polling(self.admin_bot.bot)
    
    async def run(self):
        """Основной цикл"""
        logger.info("🚀 Запуск AutoPoster...")
        
        # Запуск планировщика
        self.run_scheduler()
        
        # Запуск админ-бота
        await self.run_admin_bot()

async def main():
    autoposter = AutoPoster()
    
    try:
        await autoposter.run()
    except KeyboardInterrupt:
        logger.info("👋 Завершение работы...")
    except Exception as e:
        logger.error(f"❌ Критическая ошибка: {e}")
    finally:
        autoposter.scheduler.shutdown()

if __name__ == "__main__":
    asyncio.run(main())