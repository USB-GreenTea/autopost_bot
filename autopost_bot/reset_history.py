import json

def reset_history():
    """Полностью очищает историю постов"""
    try:
        data = {
            "hashes": [],
            "posted_urls": [],
            "last_cleanup": "2024-01-20"
        }
        with open('posted_hashes.json', 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        print("✅ История постов полностью очищена!")
    except Exception as e:
        print(f"❌ Ошибка: {e}")

if __name__ == "__main__":
    reset_history()