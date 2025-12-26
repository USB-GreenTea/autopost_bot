import asyncio
import aiohttp
import yaml

async def test_models():
    """Тестируем разные модели Perplexity"""
    
    # Загружаем конфиг
    with open('config.yaml', 'r', encoding='utf-8') as f:
        config = yaml.safe_load(f)
    
    api_key = config['perplexity']['api_key']
    
    # Список моделей для тестирования
    models_to_test = [
        "llama-3.1-sonar-large-32k-online",
        "llama-3.1-sonar-small-32k-online", 
        "llama-3.1-8b-instant",
        "llama-3.1-70b-instant",
        "mixtral-8x7b-instruct"
    ]
    
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }
    
    for model in models_to_test:
        print(f"Testing model: {model}")
        
        payload = {
            "model": model,
            "messages": [
                {
                    "role": "user",
                    "content": "Привет! Ответь коротко: какая сегодня дата?"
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
                        print(f"✅ {model} - WORKING")
                        data = await response.json()
                        print(f"   Response: {data['choices'][0]['message']['content']}")
                    else:
                        error = await response.text()
                        print(f"❌ {model} - FAILED: {response.status} - {error}")
                        
        except Exception as e:
            print(f"❌ {model} - ERROR: {e}")
        
        print("-" * 50)

if __name__ == "__main__":
    asyncio.run(test_models())