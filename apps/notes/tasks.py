import json
import logging
import re
import secrets
import threading
import time
from datetime import timedelta

from asgiref.sync import async_to_sync
from celery import shared_task
from channels.layers import get_channel_layer
from django.conf import settings
from django.core.cache import cache
from django.db.models import Q
from django.utils import timezone
from groq import Groq

COLOR_RANGES = {
    'positive': [
        '#16a34a',
        '#15803d',
        '#047857',
        '#0e7490',
        '#0891b2',
        '#059669',
        '#10b981',
        '#34d399',
    ],
    'negative': [
        '#dc2626',
        '#ef4444',
        '#f87171',
        '#e11d48',
        '#f43f5e',
        '#fb7185',
        '#e879f9',
        '#c026d3',
    ],
    'neutral': [
        '#3b82f6',
        '#60a5fa',
        '#93c5fd',
        '#38bdf8',
        '#7dd3fc',
        '#67e8f9',
        '#6366f1',
        '#818cf8',
    ],
    'philosophical': [
        '#a855f7',
        '#c084fc',
        '#d8b4fe',
        '#e879f9',
        '#f0abfc',
        '#8b5cf6',
        '#7c3aed',
        '#9333ea',
    ],
}

MAX_SUMMARY_LENGTH = 2000  # обрезка саммари, чтобы не переполнять WS/UI
MAX_TAGS = 5  # 3-5 тегов — больше отбраковываем
MAX_TAG_LENGTH = 50  # = tags CharField(max_length=50) в модели Note
MAX_PROMPT_CHARS = 6000  # лимит текста заметки в промпте
STALE_AI_SECONDS = 900  # старше этого — считаем пайплайн зависшим
PIPELINE_DEADLINE_SECONDS = 600  # общий бюджет AI-пайплайна на заметку (3 шага × ретраи с запасом)
HEX_COLOR_RE = re.compile(r'^#[0-9A-Fa-f]{6}$')

logger = logging.getLogger(__name__)


def _friendly_ai_error(exc) -> str:
    """Мапит исключение в код причины — текст локализует фронтенд по коду."""
    name = type(exc).__name__.lower()
    text = str(exc).lower()
    if 'timeout' in name or 'timed out' in text:
        return 'timeout'
    if 'ssl' in name or 'ssl' in text:
        return 'ssl'
    if 'auth' in name:
        return 'auth'
    if 'rate' in name or '429' in text:
        return 'rate_limit'
    if 'connection' in name or 'connect' in name:
        return 'connection'
    return 'generic'


_groq_client = None


def _get_groq_client() -> Groq:
    global _groq_client
    if _groq_client is None:
        _groq_client = Groq(api_key=settings.GROQ_API_KEY, timeout=settings.GROQ_TIMEOUT)
    return _groq_client


class GroqRateLimited(Exception):
    """Слоты Groq заняты дольше GROQ_QUEUE_TIMEOUT — задача уйдёт в ретрай с backoff."""


# Глобальный семафор на запросы к Groq
_groq_semaphore = threading.Semaphore(settings.GROQ_MAX_CONCURRENT)


def ask_groq(prompt: str) -> str:
    if not _groq_semaphore.acquire(timeout=settings.GROQ_QUEUE_TIMEOUT):
        raise GroqRateLimited('groq concurrency limit reached')
    try:
        response = _get_groq_client().chat.completions.create(
            model=settings.GROQ_MODEL,
            messages=[{'role': 'user', 'content': prompt}],
            temperature=0.3,
            max_tokens=settings.GROQ_MAX_TOKENS,
        )
        return (response.choices[0].message.content or '').strip()
    finally:
        _groq_semaphore.release()


def _pipeline_expired(note_id: str) -> bool:
    """True, если суммарное время пайплайна превысило дедлайн (ключ ставит _queue_ai_pipeline)."""
    until = cache.get(f'ai:pipeline:until:{note_id}')
    return until is not None and time.time() > until


def _abort_if_expired(note) -> bool:
    """Дедлайн пайплайна: FAILED + причина, залежавшуюся задачу воркер не выполняет."""
    if not _pipeline_expired(str(note.id)):
        return False
    from .models import Note

    err = 'deadline'
    Note.objects.filter(pk=note.pk).update(ai_status=Note.AIStatus.FAILED, ai_error=err)
    note.ai_status = Note.AIStatus.FAILED
    note.ai_error = err
    _notify_user(note)
    _release_pipeline_lock(str(note.id))
    return True


def _mark_processing(note_id: str):
    """Ставит PROCESSING и ai_started_at (однократно — staleness меряется от старта)."""
    from .models import Note

    Note.objects.filter(pk=note_id, ai_started_at__isnull=True).update(ai_started_at=timezone.now())
    Note.objects.filter(pk=note_id).update(ai_status=Note.AIStatus.PROCESSING)


def _prompt_text(text: str) -> str:
    """Ограничивает текст заметки в промпте и убирает NUL (см. MAX_PROMPT_CHARS)."""
    text = (text or '').replace('\x00', '').strip()
    return text[:MAX_PROMPT_CHARS]


def _validate_summary(raw: str) -> str:
    """Валидирует и нормализует саммари, пришедшее от LLM."""
    summary = (raw or '').replace('\x00', '').strip()
    if not summary:
        raise ValueError('LLM returned empty summary')
    return summary[:MAX_SUMMARY_LENGTH]


def _validate_tags_payload(raw: str) -> list[dict]:
    """Строгий разбор JSON-ответа с тегами."""
    clean = (raw or '').strip()
    # Убираем возможную markdown-обёртку
    clean = clean.replace('```json', '').replace('```', '').strip()
    if not clean.startswith('['):
        start, end = clean.find('['), clean.rfind(']')
        if start == -1 or end <= start:
            raise ValueError('LLM response does not contain a JSON array')
        clean = clean[start : end + 1]

    try:
        parsed = json.loads(clean)
    except json.JSONDecodeError as exc:
        raise ValueError(f'LLM response is not valid JSON: {exc}') from exc

    if isinstance(parsed, dict):
        parsed = parsed.get('tags')
    if not isinstance(parsed, list):
        raise ValueError('LLM response is not a JSON array')

    validated = []
    for item in parsed[:MAX_TAGS]:
        if not isinstance(item, dict):
            continue
        tag = str(item.get('tag') or '').replace('\x00', '').strip().lower()[:MAX_TAG_LENGTH]
        if not tag:
            continue
        emotion = item.get('emotion') if item.get('emotion') in COLOR_RANGES else 'neutral'
        color = item.get('color')
        allowed = COLOR_RANGES[emotion]
        if not isinstance(color, str) or not HEX_COLOR_RE.match(color) or color not in allowed:
            color = secrets.choice(allowed)
        validated.append({'tag': tag, 'emotion': emotion, 'color': color})

    if not validated:
        raise ValueError('LLM returned no valid tags')
    return validated


def _notify_user(note):
    try:
        channel_layer = get_channel_layer()
        async_to_sync(channel_layer.group_send)(
            f'user_{note.user_id}',
            {
                'type': 'note_updated',
                'note_id': str(note.id),
                'note_title': note.title,
                'ai_status': note.ai_status,
                'ai_error': note.ai_error,
                'summary': note.summary,
                'tags': note.tags,
                'tags_with_emotions': note.tags_with_emotions,
            },
        )
    except Exception as exc:
        logger.warning('WebSocket notify failed for note %s: %s', note.id, exc)


def _release_pipeline_lock(note_id: str):
    """Пайплайн завершён (успех/фейл/дедлайн) — освобождаем lock до STALE_AI_SECONDS."""
    cache.delete(f'ai:pipeline:{note_id}')
    cache.delete(f'ai:pipeline:until:{note_id}')


@shared_task(bind=True, max_retries=3, retry_backoff=10, retry_backoff_max=600, retry_jitter=True)
def generate_summary(self, note_id: str):
    """AI-саммари заметки — задача chord-пайплайна."""
    from .models import Note

    try:
        note = Note.objects.get(id=note_id)
    except Note.DoesNotExist:
        logger.warning(
            'generate_summary: note %s was deleted before processing — task skipped', note_id
        )
        return

    if _abort_if_expired(note):
        return

    started = time.monotonic()
    try:
        _mark_processing(note_id)
        note.ai_status = Note.AIStatus.PROCESSING

        prompt = (
            'Analyze the text language and write a summary in THE SAME language as the text.\n'
            'If text is Russian - write in Russian. If English - in English. If German - in German. And so on.\n'
            'Write 2-3 sentences, only the essence, no preamble.\n\n'
            f'Text: {_prompt_text(note.content)}'
        )
        note.summary = _validate_summary(ask_groq(prompt))
        note.save(update_fields=['summary'])
        _notify_user(note)
        logger.info('generate_summary %s ok in %.2fs', note_id, time.monotonic() - started)

    except Exception as exc:
        logger.error(
            'generate_summary failed for %s after %.2fs: %s',
            note_id,
            time.monotonic() - started,
            _friendly_ai_error(exc),
        )
        if self.request.retries >= self.max_retries or _pipeline_expired(note_id):
            err = _friendly_ai_error(exc)
            Note.objects.filter(pk=note_id).update(ai_status=Note.AIStatus.FAILED, ai_error=err)
            note.ai_status = Note.AIStatus.FAILED
            note.ai_error = err
            _notify_user(note)
            _release_pipeline_lock(note_id)
            return
        raise self.retry(exc=exc) from exc


@shared_task(bind=True, max_retries=3, retry_backoff=10, retry_backoff_max=600, retry_jitter=True)
def generate_tags(self, note_id: str):
    """AI-теги заметки — задача chord-пайплайна."""
    from .models import Note

    try:
        note = Note.objects.get(id=note_id)
    except Note.DoesNotExist:
        logger.warning(
            'generate_tags: note %s was deleted before processing — task skipped', note_id
        )
        return

    if _abort_if_expired(note):
        return

    started = time.monotonic()
    try:
        prompt = (
            f'Analyze the text and extract 3-5 key tags.\n\n'
            f'For each tag:\n'
            f'1. Determine emotion: positive, negative, neutral, or philosophical\n'
            f'2. Choose a unique hex color from the allowed range for that emotion:\n'
            f'   - positive: {COLOR_RANGES["positive"]}\n'
            f'   - negative: {COLOR_RANGES["negative"]}\n'
            f'   - neutral: {COLOR_RANGES["neutral"]}\n'
            f'   - philosophical: {COLOR_RANGES["philosophical"]}\n'
            f'3. Write the tag in the SAME language as the text '
            f'(if Russian - tags in Russian, if German - tags in German)\n\n'
            f'Return ONLY a JSON array, no explanations, no markdown:\n'
            f'[{{"tag": "example", "emotion": "positive", "color": "#16a34a"}}]\n\n'
            f'Text: {_prompt_text(note.content)}'
        )
        tags_data = _validate_tags_payload(ask_groq(prompt))

        note.tags = [item['tag'] for item in tags_data]
        note.tags_with_emotions = tags_data
        note.save(update_fields=['tags', 'tags_with_emotions'])
        _notify_user(note)
        logger.info('generate_tags %s ok in %.2fs', note_id, time.monotonic() - started)

    except Exception as exc:
        logger.error(
            'generate_tags failed for %s after %.2fs: %s',
            note_id,
            time.monotonic() - started,
            _friendly_ai_error(exc),
        )
        if self.request.retries >= self.max_retries or _pipeline_expired(note_id):
            err = _friendly_ai_error(exc)
            Note.objects.filter(pk=note_id).update(ai_status=Note.AIStatus.FAILED, ai_error=err)
            note.ai_status = Note.AIStatus.FAILED
            note.ai_error = err
            _notify_user(note)
            _release_pipeline_lock(note_id)
            return
        raise self.retry(exc=exc) from exc


@shared_task(bind=True, max_retries=3, retry_backoff=10, retry_backoff_max=600, retry_jitter=True)
def generate_embedding(self, note_id: str):
    """Векторный эмбеддинг — chord-callback после summary и tags."""
    from .embeddings import get_embedding
    from .models import Note

    try:
        note = Note.objects.get(id=note_id)
    except Note.DoesNotExist:
        logger.warning(
            'generate_embedding: note %s was deleted before processing — task skipped', note_id
        )
        return

    if _abort_if_expired(note):
        return

    started = time.monotonic()
    try:
        tags_str = ' '.join(note.tags) if note.tags else ''
        text = ' '.join(filter(None, [note.title, note.summary, tags_str, note.content]))
        note.embedding = get_embedding(text)
        if note.ai_status != Note.AIStatus.FAILED:
            note.ai_status = Note.AIStatus.DONE
        note.save(update_fields=['embedding', 'ai_status'])
        _notify_user(note)
        logger.info('generate_embedding %s ok in %.2fs', note_id, time.monotonic() - started)
        _release_pipeline_lock(note_id)

    except Exception as exc:
        logger.error(
            'generate_embedding failed for %s after %.2fs: %s',
            note_id,
            time.monotonic() - started,
            _friendly_ai_error(exc),
        )
        if self.request.retries >= self.max_retries or _pipeline_expired(note_id):
            err = _friendly_ai_error(exc)
            Note.objects.filter(pk=note_id).update(ai_status=Note.AIStatus.FAILED, ai_error=err)
            note.ai_status = Note.AIStatus.FAILED
            note.ai_error = err
            _notify_user(note)
            _release_pipeline_lock(note_id)
            return
        raise self.retry(exc=exc) from exc


@shared_task
def embed_query(text: str) -> list:
    """Эмбеддинг произвольного текста — вызывается поиском из web-процесса."""
    from .embeddings import get_embedding

    return get_embedding(text)


@shared_task
def ai_pipeline_failed(note_id: str):
    """on_error chord-пайплайна: FAILED + эмбеддинг из доступного текста."""
    from .embeddings import get_embedding
    from .models import Note

    try:
        note = Note.objects.get(id=note_id)
    except Note.DoesNotExist:
        logger.warning(
            'ai_pipeline_failed: note %s was deleted before processing — task skipped', note_id
        )
        return

    if note.ai_error is None:
        note.ai_error = 'generic'
        Note.objects.filter(pk=note_id, ai_error__isnull=True).update(ai_error=note.ai_error)
    note.ai_status = Note.AIStatus.FAILED
    Note.objects.filter(pk=note_id).update(ai_status=Note.AIStatus.FAILED)

    if note.embedding is None:
        try:
            tags_str = ' '.join(note.tags) if note.tags else ''
            text = ' '.join(filter(None, [note.title, note.summary, tags_str, note.content]))
            note.embedding = get_embedding(text)
            note.save(update_fields=['embedding'])
        except Exception as exc:
            logger.error('Fallback embedding failed for %s: %s', note_id, exc)

    _notify_user(note)
    _release_pipeline_lock(note_id)


@shared_task
def requeue_stale_ai(stale_after: int = STALE_AI_SECONDS):
    """Переотправка зависших pending/processing"""
    from .models import Note

    cutoff = timezone.now() - timedelta(seconds=stale_after)
    stale = list(
        Note.objects.filter(
            ai_status__in=[Note.AIStatus.PENDING, Note.AIStatus.PROCESSING],
        ).filter(
            Q(ai_started_at__lt=cutoff) | Q(ai_started_at__isnull=True, updated_at__lt=cutoff)
        )[:50]
    )
    if not stale:
        return

    from .views import _queue_ai_pipeline

    for note in stale:
        Note.objects.filter(pk=note.pk).update(
            ai_status=Note.AIStatus.PENDING,
            ai_error=None,
            ai_started_at=timezone.now(),
        )
        _queue_ai_pipeline(str(note.id))
    logger.info('requeue_stale_ai: requeued %s stale notes', len(stale))
