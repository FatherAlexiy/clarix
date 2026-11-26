"""
Тесты серверной санитизации HTML заметок (nh3 в NoteSerializer.validate_content):
  XSS-векторы вырезаются на сервере, Tiptap-разметка сохраняется.
DOMPurify на клиенте — только рендер, в БД HTML должен попадать чистым.
"""

from unittest.mock import patch

import pytest

from apps.notes.serializers import NoteSerializer
from tests.factories import NoteFactory

NOTES_LIST = '/api/notes/'


def clean(html):
    return NoteSerializer().validate_content(html)


# ─── XSS-векторы ──────────────────────────────────────────────────────────────


def test_script_tag_removed_with_content():
    assert clean('<p>ok</p><script>alert(1)</script>') == '<p>ok</p>'


def test_event_handler_removed():
    assert clean('<p onclick="evil()">ok</p><img src="https://x/i.png" onerror="evil()">') == (
        '<p>ok</p><img src="https://x/i.png">'
    )


def test_javascript_url_removed():
    out = clean('<a href="javascript:evil()">l</a>')
    assert 'javascript:' not in out
    assert '<a' in out  # тег остался, опасный href вырезан


def test_style_tag_removed():
    assert clean('<style>body{}</style><p>ok</p>') == '<p>ok</p>'


# ─── Tiptap-разметка сохраняется ──────────────────────────────────────────────


def test_tiptap_markup_preserved():
    html = (
        '<h2>Заголовок</h2><p>Текст <strong>жирный</strong> <em>курсив</em> '
        '<u>подчёркнутый</u> <s>зачёркнутый</s> <code>code</code></p>'
        '<blockquote>quote</blockquote><ul><li>item</li></ul><hr>'
    )
    assert clean(html) == html


def test_task_list_data_attributes_kept():
    html = (
        '<ul data-type="taskList"><li data-checked="true" data-type="taskItem"><p>t</p></li></ul>'
    )
    assert clean(html) == html


def test_highlight_data_color_kept():
    html = '<p><mark data-color="#16a34a" data-style="background-color: #16a34a;">hi</mark></p>'
    assert clean(html) == html


def test_code_block_class_kept():
    assert clean('<pre><code class="language-python">x=1</code></pre>') == (
        '<pre><code class="language-python">x=1</code></pre>'
    )


def test_link_target_and_rel():
    out = clean('<a href="https://a.b" target="_blank">l</a>')
    assert 'target="_blank"' in out
    assert 'rel="noopener noreferrer"' in out


def test_disallowed_tags_unwrapped_text_kept():
    assert clean('<p>a</p><table><tr><td>b</td></tr></table>') == '<p>a</p>b'


def test_plain_text_unchanged():
    text = 'Просто текст\nбез html'
    assert clean(text) == text


# ─── Через API ────────────────────────────────────────────────────────────────


@pytest.mark.django_db
@patch('apps.notes.views._queue_ai_pipeline')
def test_create_note_content_sanitized(mock_pipeline, auth_client):
    payload = {
        'title': 'T',
        'content': '<p>ok</p><script>alert(1)</script><img src="https://x/i.png" onerror="evil()">',
    }
    response = auth_client.post(NOTES_LIST, payload, format='multipart')

    assert response.status_code == 201
    content = response.data['content']
    assert '<script' not in content
    assert 'onerror' not in content
    assert '<p>ok</p>' in content
    assert '<img src="https://x/i.png"' in content
    mock_pipeline.assert_called_once()


@pytest.mark.django_db
def test_update_note_content_sanitized(auth_client, user):
    note = NoteFactory(user=user)
    payload = {'title': note.title, 'content': '<p>a</p><script>alert(1)</script>'}
    response = auth_client.patch(f'/api/notes/{note.id}/', payload, format='multipart')

    assert response.status_code == 200
    assert '<script' not in response.data['content']
    assert '<p>a</p>' in response.data['content']


# ─── NUL-символы ──────────────────────────────────────────────────────────────


def test_control_chars_removed_from_content():
    out = clean('<p>лю\x00бовь\x07</p>\x1f<p>ок</p>')
    assert '\x00' not in out and '\x07' not in out and '\x1f' not in out
    assert '<p>ок</p>' in out


def test_control_chars_removed_from_title():
    assert NoteSerializer().validate_title('заметка\x00ок') == 'заметкаок'


@pytest.mark.django_db
@patch('apps.notes.views._queue_ai_pipeline')
def test_note_with_control_chars_created_via_api(_queue, auth_client):
    """Управляющие символы вырезаются из title/content до записи в БД."""
    response = auth_client.post(
        NOTES_LIST,
        {'title': 'lu\x01ck', 'content': '<p>текст\x07с control</p>'},
        format='json',
    )

    assert response.status_code == 201
    assert response.data['title'] == 'luck'
    assert '\x01' not in response.data['title']
    assert '\x07' not in response.data['content']


@pytest.mark.django_db
def test_note_with_nul_rejected_by_api(auth_client):
    """NUL не проходит API (валидатор DRF) — источник NUL в БД только ответ LLM."""
    response = auth_client.post(
        NOTES_LIST,
        {'title': 'lu\x00ck', 'content': '<p>ok</p>'},
        format='json',
    )

    assert response.status_code == 400
    assert 'ноль-байт' in str(response.data)
