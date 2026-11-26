"""Паритет фронтовых i18n-словарей: ru и en должны содержать одинаковые ключи,
а коды причин ai_error бэкенда — иметь тексты в словарях (единый источник текстов).
"""

import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
_KEY_RE = re.compile(r"^\s*'([^']+)':", re.M)

# Коды ai_error, которые кладёт бэкенд (apps/notes/tasks.py + _abort_if_expired)
AI_ERROR_CODES = ('timeout', 'auth', 'rate_limit', 'connection', 'deadline', 'generic')


def _keys(locale: str) -> set:
    path = BASE_DIR / 'static' / 'js' / 'i18n' / f'{locale}.js'
    return set(_KEY_RE.findall(path.read_text(encoding='utf-8')))


def test_ru_en_key_parity():
    """Расхождение ключей ru/en ловим тестом, а не console.warn в рантайме."""
    ru, en = _keys('ru'), _keys('en')
    assert ru == en, f'только в ru: {sorted(ru - en)}; только в en: {sorted(en - ru)}'


def test_ai_error_codes_have_i18n_texts():
    for code in AI_ERROR_CODES:
        assert f'ai.error.{code}' in _keys('ru'), f'нет ключа ai.error.{code} в ru'
        assert f'ai.error.{code}' in _keys('en'), f'нет ключа ai.error.{code} в en'
