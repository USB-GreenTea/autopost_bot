import json
import hashlib
from datetime import datetime

def cleanup_duplicates():
    """Очищает файл с хешами от дубликатов"""
    try:
        with open('posted_hashes.json', 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        hashes = data.get('hashes', [])
        original_count = len(hashes)
        
        # Удаляем дубликаты
        unique_hashes = list(set(hashes))
        new_count = len(unique_hashes)
        
        data['hashes'] = unique_hashes
        data['last_cleanup'] = datetime.now().strftime('%Y-%m-%d')
        
        with open('posted_hashes.json', 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        
        print(f"✅ Очищено дубликатов: {original_count - new_count}")
        print(f"📊 Было: {original_count}, стало: {new_count}")
        
    except Exception as e:
        print(f"❌ Ошибка: {e}")

if __name__ == "__main__":
    cleanup_duplicates()