import asyncio
import os
import sys

# Добавляем текущую директорию в путь Python
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

try:
    from app import Config, PromptManager, HashStorage
except Exception as e:
    print(f"Import error: {e}")
    sys.exit(1)

def test_basics():
    print("Testing basic components...")
    
    # Тест конфигурации
    try:
        config = Config()
        print("✓ Config loaded successfully")
        print(f"  - Perplexity API: {'Set' if config.perplexity_api_key else 'Not set'}")
        print(f"  - Telegram Token: {'Set' if config.telegram_bot_token else 'Not set'}")
        print(f"  - Channel ID: {config.telegram_channel_id}")
        print(f"  - Admin User ID: {config.admin_user_id}")
        print(f"  - Schedule times: {config.schedule_times}")
    except Exception as e:
        print(f"✗ Config error: {e}")
        return False
    
    # Тест промпта
    try:
        pm = PromptManager()
        prompt = pm.get_prompt()
        print(f"✓ Prompt loaded: {len(prompt)} characters")
        if prompt:
            print(f"  First 100 chars: {prompt[:100]}...")
        else:
            print("  WARNING: Prompt is empty!")
    except Exception as e:
        print(f"✗ Prompt error: {e}")
        return False
    
    # Тест хешей
    try:
        hs = HashStorage()
        print(f"✓ Hash storage: {len(hs.hashes)} hashes")
    except Exception as e:
        print(f"✗ Hash storage error: {e}")
        return False
    
    print("\nAll basic tests passed! ✅")
    return True

if __name__ == "__main__":
    success = test_basics()
    if not success:
        print("\nSome tests failed. Please check the configuration files.")
        sys.exit(1)