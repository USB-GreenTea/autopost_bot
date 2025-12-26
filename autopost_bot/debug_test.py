import asyncio
import logging
import sys
import os

# Настройка логирования
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

async def test_full_flow():
    """Тест полного цикла публикации"""
    try:
        from app import AutoPoster
        
        logger.info("🧪 Тестирование полного цикла...")
        autoposter = AutoPoster()
        
        # Тестируем только одну публикацию
        logger.info("1. Тест публикации...")
        result = await autoposter.publish_single_news()
        
        if result:
            logger.info("✅ Тест успешен! Система готова к работе.")
        else:
            logger.info("❌ Тест не прошел. Проверьте логи для деталей.")
            
        return result
        
    except Exception as e:
        logger.error(f"💥 Критическая ошибка: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return False

if __name__ == "__main__":
    result = asyncio.run(test_full_flow())
    if result:
        print("\n🎉 Все тесты пройдены! Запускайте основное приложение.")
    else:
        print("\n⚠️  Есть проблемы. Проверьте конфигурацию.")
        sys.exit(1)