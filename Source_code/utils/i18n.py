import json
import os

with open(os.path.join(os.path.dirname(__file__), "translations.json"), encoding="utf-8") as f:
    _translations = json.load(f)

_lang = "en"

def set_language(lang):
    global _lang
    _lang = lang if lang in _translations else "en"

def tr(key):
    return _translations.get(_lang, {}).get(key, key)