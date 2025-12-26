import asyncio
import aiohttp
import yaml
import json

async def get_available_models():
    """Получаем список доступных моделей через API"""
    
    # Загружаем конфиг
    with open('config.yaml', 'r', encoding='utf-8') as f:
        config = yaml.safe_load(f)
    
    api_key = config['perplexity']['api_key']
    
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }
    
    # Попробуем получить модели через список
    models_to_check = [
        "sonar-reasoning", "sonar", "sonar-small", "sonar-medium",
        "llama-3-sonar-small-32k", "llama-3-sonar-large-32k",
        "llama-3.1-8b-instruct", "llama-3.1-70b-instruct",
        "mistral-7b-instruct", "mixtral-8x7b-instruct",
        "codellama-34b-instruct", "claude-3-sonnet"
    ]
    
    # Также попробуем без суффиксов
    base_models = ["sonar", "llama-3-sonar-large", "llama-3-sonar-small"]
    
    print("🔍 Проверка доступных моделей Perplexity API...")
    
    working_models = []
    
    for model in models_to_check + base_models:
        print(f"Testing: {model}")
        
        payload = {
            "model": model,
            "messages": [
                {
                    "role": "user",
                    "content": "Ответь одним предложением: какая сегодня дата?"
                }
            ],
            "max_tokens": 50
        }
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    "https://api.perplexity.ai/chat/completions",
                    headers=headers,
                    json=payload,
                    timeout=10
                ) as response:
                    if response.status == 200:
                        working_models.append(model)
                        data = await response.json()
                        answer = data['choices'][0]['message']['content']
                        print(f"✅ {model} - РАБОТАЕТ: {answer}")
                    else:
                        error = await response.text()
                        error_data = json.loads(error)
                        print(f"❌ {model} - Ошибка: {error_data['error']['message']}")
                        
        except Exception as e:
            print(f"❌ {model} - Исключение: {e}")
        
        print("-" * 50)
    
    return working_models

async def main():
    working_models = await get_available_models()
    
    print("\n" + "="*60)
    print("📊 РЕЗУЛЬТАТЫ:")
    if working_models:
        print(f"✅ Рабочие модели: {working_models}")
        print(f"🎯 Рекомендуемая модель: {working_models[0]}")
    else:
        print("❌ Не найдено рабочих моделей")
        print("\n🔧 Возможные причины:")
        print("1. Неверный API ключ")
        print("2. Закончились кредиты в аккаунте Perplexity")
        print("3. Изменились названия моделей")
        print("\n📖 Проверьте документацию: https://docs.perplexity.ai/")

if __name__ == "__main__":
    asyncio.run(main())