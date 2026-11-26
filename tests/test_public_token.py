"""
Тесты ротации public_token: повторное включение публичности генерирует новый токен,
старая ссылка перестаёт работать (404).
"""

import pytest

from tests.factories import NoteFactory

NOTES_LIST = '/api/notes/'
PUBLIC_URL = '/api/notes/public/{}/'


def _toggle(client, note, value):
    return client.patch(f'{NOTES_LIST}{note.id}/', {'is_public': value}, format='json')


# ─── Ротация при повторном включении ─────────────────────────────────────────


@pytest.mark.django_db
def test_token_rotated_on_re_enable(auth_client, user):
    note = NoteFactory(user=user, is_public=False)

    token1 = _toggle(auth_client, note, True).data['public_token']
    assert auth_client.get(PUBLIC_URL.format(token1)).status_code == 200

    _toggle(auth_client, note, False)
    token2 = _toggle(auth_client, note, True).data['public_token']

    assert token2 != token1
    # старая ссылка умерла, новая работает
    assert auth_client.get(PUBLIC_URL.format(token1)).status_code == 404
    assert auth_client.get(PUBLIC_URL.format(token2)).status_code == 200


@pytest.mark.django_db
def test_token_stable_while_public(auth_client, user):
    note = NoteFactory(user=user, is_public=False)

    token1 = _toggle(auth_client, note, True).data['public_token']
    token2 = _toggle(auth_client, note, True).data['public_token']  # повторный PATCH без выключения

    assert token2 == token1


@pytest.mark.django_db
def test_token_not_rotated_on_disable(auth_client, user):
    note = NoteFactory(user=user, is_public=False)

    token1 = _toggle(auth_client, note, True).data['public_token']
    token2 = _toggle(auth_client, note, False).data['public_token']

    assert token2 == token1


@pytest.mark.django_db
def test_new_note_keeps_token_on_first_enable(auth_client, user):
    """Первое включение публичности — токен создаётся и работает (не «ротация»)."""
    note = NoteFactory(user=user, is_public=False)

    response = _toggle(auth_client, note, True)
    token = response.data['public_token']

    assert token
    assert auth_client.get(PUBLIC_URL.format(token)).status_code == 200
