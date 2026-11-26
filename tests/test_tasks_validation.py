"""
Тесты валидации ответов LLM (apps.notes.tasks):
  _validate_summary, _validate_tags_payload, _prompt_text.
Чистые функции — БД не нужна.
"""

import json

import pytest

from apps.notes.tasks import (
    MAX_PROMPT_CHARS,
    MAX_SUMMARY_LENGTH,
    MAX_TAGS,
    _prompt_text,
    _validate_summary,
    _validate_tags_payload,
)

# ─── _validate_summary ────────────────────────────────────────────────────────


def test_validate_summary_strips_whitespace():
    assert _validate_summary('  краткое саммари  ') == 'краткое саммари'


def test_validate_summary_empty_raises():
    with pytest.raises(ValueError):
        _validate_summary('   ')
    with pytest.raises(ValueError):
        _validate_summary(None)


def test_validate_summary_truncates_to_limit():
    long = 'x' * (MAX_SUMMARY_LENGTH + 100)
    assert len(_validate_summary(long)) == MAX_SUMMARY_LENGTH


# ─── _validate_tags_payload ───────────────────────────────────────────────────


def test_tags_valid_array():
    payload = [
        {'tag': 'django', 'emotion': 'neutral', 'color': '#3b82f6'},
        {'tag': 'python', 'emotion': 'positive', 'color': '#16a34a'},
    ]
    raw = 'Вот теги: ' + json.dumps(payload) + ' — готово.'
    result = _validate_tags_payload(raw)
    assert [r['tag'] for r in result] == ['django', 'python']


def test_tags_markdown_wrapper_stripped():
    raw = '```json\n[{"tag": "a", "emotion": "neutral", "color": "#3b82f6"}]\n```'
    result = _validate_tags_payload(raw)
    assert len(result) == 1 and result[0]['tag'] == 'a'


def test_tags_dict_wrapper_unwrapped():
    raw = '{"tags": [{"tag": "a", "emotion": "neutral", "color": "#3b82f6"}]}'
    result = _validate_tags_payload(raw)
    assert len(result) == 1


def test_tags_no_json_raises():
    with pytest.raises(ValueError):
        _validate_tags_payload('совсем не JSON')
    with pytest.raises(ValueError):
        _validate_tags_payload('{"broken": [}')
    with pytest.raises(ValueError):
        _validate_tags_payload('[]')  # нет валидных тегов


def test_tags_more_than_max_cut():
    payload = [
        {'tag': f't{i}', 'emotion': 'neutral', 'color': '#3b82f6'} for i in range(MAX_TAGS + 3)
    ]
    result = _validate_tags_payload(json.dumps(payload))
    assert len(result) == MAX_TAGS


def test_tags_unknown_emotion_falls_back_to_neutral():
    raw = '[{"tag": "a", "emotion": "hysterical", "color": "#dc2626"}]'
    result = _validate_tags_payload(raw)
    assert result[0]['emotion'] == 'neutral'
    # цвет вне допустимого диапазона neutral заменяется случайным из этого диапазона
    assert result[0]['color'] in {
        '#3b82f6',
        '#60a5fa',
        '#93c5fd',
        '#38bdf8',
        '#7dd3fc',
        '#67e8f9',
        '#6366f1',
        '#818cf8',
    }


def test_tags_invalid_color_replaced():
    raw = '[{"tag": "a", "emotion": "positive", "color": "red"}]'
    result = _validate_tags_payload(raw)
    assert result[0]['color'].startswith('#')


def test_tags_lowercased_and_truncated():
    raw = '[{"tag": "' + 'X' * 80 + '", "emotion": "neutral", "color": "#3b82f6"}]'
    result = _validate_tags_payload(raw)
    assert result[0]['tag'] == 'x' * 50


# ─── _prompt_text ─────────────────────────────────────────────────────────────


def test_prompt_text_truncated():
    assert len(_prompt_text('a' * (MAX_PROMPT_CHARS + 500))) == MAX_PROMPT_CHARS


def test_prompt_text_none_safe():
    assert _prompt_text(None) == ''


# ─── NUL-символы (ValueError: A string literal cannot contain NUL) ────────────


def test_summary_strips_nul():
    assert _validate_summary('саммари\x00 с NUL') == 'саммари с NUL'


def test_prompt_text_strips_nul():
    assert '\x00' not in _prompt_text('текст\x00заметки')
    assert _prompt_text('текст\x00заметки') == 'текстзаметки'


def test_tags_strip_nul():
    raw = '[{"tag": "лю\\u0000бовь", "emotion": "neutral", "color": "#3b82f6"}]'
    result = _validate_tags_payload(raw)
    assert result[0]['tag'] == 'любовь'
