import hashlib
import logging
import re
import time

from celery import chord, group
from django.conf import settings
from django.core.cache import cache
from django.utils import timezone
from django.utils.translation import gettext as _
from django_filters.rest_framework import DjangoFilterBackend
from pgvector.django import CosineDistance
from rest_framework import filters, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from config.rate_limits import (
    check_note_create_limit,
    check_note_search_limit,
    check_public_note_limit,
)

from .models import Note
from .serializers import NoteSerializer, PublicNoteSerializer
from .tasks import (
    PIPELINE_DEADLINE_SECONDS,
    STALE_AI_SECONDS,
    _friendly_ai_error,
    ai_pipeline_failed,
    embed_query,
    generate_embedding,
    generate_summary,
    generate_tags,
)

logger = logging.getLogger(__name__)

QUERY_EMBEDDING_TTL = 3600  # кэш эмбеддингов поисковых запросов (сек)
QUERY_EMBEDDING_CACHE_MAX = 500  # максимум кэшированных векторов запросов
HYBRID_CANDIDATES = 50  # размер каждой ветки (FTS/вектор) до RRF-слияния
RRF_K = 60  # константа Reciprocal Rank Fusion


def _release_pipeline_lock(note_id: str):
    cache.delete(f'ai:pipeline:{note_id}')
    cache.delete(f'ai:pipeline:until:{note_id}')


def _mark_pipeline_failed(note_id: str, err: str):
    """Пайплайн невозможно поставить в брокер: FAILED + причина сразу, без 15 минут PENDING."""
    from .tasks import _notify_user

    Note.objects.filter(pk=note_id).update(ai_status=Note.AIStatus.FAILED, ai_error=err)
    note = Note.objects.filter(pk=note_id).first()
    if note:
        _notify_user(note)
    _release_pipeline_lock(note_id)


def _queue_ai_pipeline(note_id: str, force: bool = False):
    """Параллельно саммари и теги, затем эмбеддинг; on_error — fallback при фейле."""
    lock_key = f'ai:pipeline:{note_id}'
    if not force and not cache.add(lock_key, 1, timeout=STALE_AI_SECONDS):
        return
    cache.set(lock_key, 1, timeout=STALE_AI_SECONDS)
    cache.set(
        f'ai:pipeline:until:{note_id}',
        time.time() + PIPELINE_DEADLINE_SECONDS,
        timeout=PIPELINE_DEADLINE_SECONDS,
    )
    try:
        chord(
            group(
                generate_summary.si(note_id).on_error(ai_pipeline_failed.si(note_id)),
                generate_tags.si(note_id).on_error(ai_pipeline_failed.si(note_id)),
            ),
            generate_embedding.si(note_id),
        )()
    except Exception as exc:
        logger.warning('ai pipeline: broker unavailable for note %s: %s', note_id, exc)
        _mark_pipeline_failed(note_id, 'connection')


def _notify_note_created(view, note):
    """WS: live-появление новой заметки в открытых списках других окон/вкладок."""
    try:
        from asgiref.sync import async_to_sync
        from channels.layers import get_channel_layer

        async_to_sync(get_channel_layer().group_send)(
            f'user_{note.user_id}',
            {'type': 'note_created', 'note': view.get_serializer(note).data},
        )
    except Exception as exc:
        logger.warning('WebSocket note_created notify failed for %s: %s', note.id, exc)


_FTS_CONFIG = settings.FTS_CONFIG

_WEBSEARCH_OP_RE = re.compile(r'"|\bOR\b|(?<!\S)-')
_WORD_RE = re.compile(r'[0-9A-Za-z\u0400-\u04FF]+')


def _fts_query(q: str):
    """Обычные слова → to_tsquery с префиксами (stem*); операторы → websearch.

    Префикс смягчает разрыв стеммера: «любов» матчит лексему «любв» (от
    «любви»), которую точный websearch не находит. Кейс «любовь» → «любви»
    закрывает векторная ветка гибридного поиска.
    """
    from django.contrib.postgres.search import SearchQuery

    if not _WEBSEARCH_OP_RE.search(q):
        words = _WORD_RE.findall(q)
        if words:
            raw = ' & '.join(f'{w}:*' for w in words)
            return SearchQuery(raw, config=_FTS_CONFIG, search_type='raw')
    return SearchQuery(q.lower(), config=_FTS_CONFIG, search_type='websearch')


def _hybrid_merge(fts_notes, vector_notes, top_k: int, rrf_k: int = RRF_K) -> list:
    """RRF-слияние двух ранжированных списков: score = сумма 1/(k + позиция)."""
    scores = {}
    for pos, note in enumerate(fts_notes, start=1):
        scores[note.id] = scores.get(note.id, 0.0) + 1.0 / (rrf_k + pos)
    for pos, note in enumerate(vector_notes, start=1):
        scores[note.id] = scores.get(note.id, 0.0) + 1.0 / (rrf_k + pos)
    return [nid for nid, _ in sorted(scores.items(), key=lambda kv: -kv[1])[:top_k]]


def _cache_query_vector(cache_key: str, query_vector):
    """Кэш эмбеддингов запросов с ограничением объёма (вытеснение старейших)."""
    cache.set(cache_key, query_vector, timeout=QUERY_EMBEDDING_TTL)
    index_key = 'ai:embed:index'
    keys = cache.get(index_key) or []
    if cache_key not in keys:
        keys.append(cache_key)
        while len(keys) > QUERY_EMBEDDING_CACHE_MAX:
            cache.delete(keys.pop(0))
        cache.set(index_key, keys, timeout=QUERY_EMBEDDING_TTL)


def _worker_alive() -> bool:
    """Хелс-чек воркера перед ожиданием embed; таймаут пинга — в VECTOR_SEARCH."""
    from celery import current_app

    timeout = float(getattr(settings, 'VECTOR_SEARCH', {}).get('worker_ping_timeout', 1.5))
    try:
        return bool(current_app.control.inspect(timeout=timeout).ping())
    except Exception as exc:
        logger.warning('Vector search: worker ping failed: %s', exc)
        return False


class NoteViewSet(viewsets.ModelViewSet):
    serializer_class = NoteSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['is_public', 'ai_status']
    ordering_fields = ['created_at', 'updated_at', 'title']
    ordering = ['-created_at']

    def get_queryset(self):
        qs = Note.objects.filter(user=self.request.user).select_related('user')
        if self.action == 'list':
            archived = self.request.query_params.get('archived', 'false').lower()
            if archived == 'true':
                return qs.filter(is_archived=True)
            return qs.filter(is_archived=False)
        return qs

    def filter_queryset(self, queryset):
        qs = super().filter_queryset(queryset)
        search = self.request.query_params.get('search', '').strip()
        if not search:
            return qs

        from django.contrib.postgres.search import SearchRank

        query = _fts_query(search)
        return (
            qs.annotate(rank=SearchRank('search_vector', query))
            .filter(search_vector=query, rank__gt=0)
            .order_by('-rank', '-created_at')
        )

    def create(self, request, *args, **kwargs):
        limited = check_note_create_limit(request)
        if limited is not None:
            return limited
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        note = serializer.save(user=self.request.user)
        _queue_ai_pipeline(str(note.id))

    def perform_update(self, serializer):
        old_content = serializer.instance.content
        old_title = serializer.instance.title
        note = serializer.save()
        if note.content != old_content or note.title != old_title:
            Note.objects.filter(pk=note.pk).update(
                ai_status=Note.AIStatus.PENDING,
                ai_error=None,
                ai_started_at=None,
            )
            _queue_ai_pipeline(str(note.id), force=True)

    # POST /api/notes/{id}/archive/
    @action(detail=True, methods=['post'], url_path='archive')
    def archive(self, request, pk=None):
        note = self.get_object()
        note.is_archived = True
        note.archived_at = timezone.now()
        note.save(update_fields=['is_archived', 'archived_at'])
        return Response(self.get_serializer(note).data)

    # POST /api/notes/{id}/unarchive/
    @action(detail=True, methods=['post'], url_path='unarchive')
    def unarchive(self, request, pk=None):
        note = self.get_object()
        note.is_archived = False
        note.archived_at = None
        note.save(update_fields=['is_archived', 'archived_at'])
        return Response(self.get_serializer(note).data)

    # POST /api/notes/{id}/generate_summary/
    @action(detail=True, methods=['post'], url_path='generate_summary')
    def regenerate_summary(self, request, pk=None):
        note = self.get_object()
        if note.ai_status == Note.AIStatus.PROCESSING:
            return Response(
                {'detail': _('Заметка уже обрабатывается')},
                status=status.HTTP_409_CONFLICT,
            )
        Note.objects.filter(pk=note.pk).update(
            ai_status=Note.AIStatus.PENDING,
            ai_error=None,
            ai_started_at=None,
        )
        note.ai_status = Note.AIStatus.PENDING
        note.ai_error = None
        _queue_ai_pipeline(str(note.id), force=True)
        return Response(self.get_serializer(note).data)

    # GET /api/notes/search/?q=текст&archived=true|false
    @action(detail=False, methods=['get'], url_path='search')
    def search(self, request):
        limited = check_note_search_limit(request)
        if limited is not None:
            return limited
        q = request.query_params.get('q', '').strip()
        if not q:
            return Response(
                {'detail': _('Параметр q обязателен')}, status=status.HTTP_400_BAD_REQUEST
            )

        vs = getattr(settings, 'VECTOR_SEARCH', {})
        top_k = int(vs.get('top_k', 10))
        max_distance = float(vs.get('max_cosine_distance', 0.75))
        candidates = int(vs.get('candidates', HYBRID_CANDIDATES))
        rrf_k = int(vs.get('rrf_k', RRF_K))
        archived = request.query_params.get('archived', 'false').lower() == 'true'

        from django.contrib.postgres.search import SearchRank

        query = _fts_query(q)
        fts_notes = list(
            Note.objects.filter(user=request.user, is_archived=archived, search_vector=query)
            .annotate(rank=SearchRank('search_vector', query))
            .filter(rank__gt=0)
            .order_by('-rank', '-created_at')[:candidates]
        )

        # Векторная ветка: эмбеддинг запроса берём из воркера (кэш → задача)
        vector_notes = []
        vector_total = 0
        vector_reason = None
        cache_key = f'ai:embed:{hashlib.sha256(q.encode()).hexdigest()}'
        query_vector = cache.get(cache_key)
        if query_vector is None and not _worker_alive():
            vector_reason = 'worker_unreachable'
        if query_vector is None and vector_reason is None:
            try:
                result = embed_query.apply_async(args=[q], retry=False)
                query_vector = result.get(timeout=int(vs.get('embed_timeout', 10)))
            except Exception as exc:
                vector_reason = f'embed_failed: {_friendly_ai_error(exc)}'
                logger.warning('Query embedding failed, hybrid falls back to FTS: %s', exc)
            else:
                _cache_query_vector(cache_key, query_vector)
        if query_vector is not None:
            from django.db import connection

            with connection.cursor() as cur:
                cur.execute(f'SET hnsw.ef_search = {int(vs.get("ef_search", 100))}')
            vector_qs = Note.objects.filter(
                user=request.user, is_archived=archived, embedding__isnull=False
            ).annotate(distance=CosineDistance('embedding', query_vector))
            vector_total = vector_qs.count()
            vector_notes = list(
                vector_qs.filter(distance__lte=max_distance).order_by('distance')[:candidates]
            )
            if not vector_notes:
                vector_reason = (
                    f'all {vector_total} embeddings exceed max_cosine_distance={max_distance}'
                    if vector_total
                    else 'no notes with embedding'
                )

        ordered_ids = _hybrid_merge(fts_notes, vector_notes, top_k, rrf_k)
        by_id = {
            n.id: n
            for n in Note.objects.filter(id__in=ordered_ids, user=request.user).select_related(
                'user'
            )
        }
        notes = [by_id[nid] for nid in ordered_ids if nid in by_id]
        log_line = (
            f'hybrid search user={request.user.pk} fts={len(fts_notes)} '
            f'vector={len(vector_notes)} merged={len(notes)} (rrf_k={rrf_k}, archived={archived})'
        )
        if vector_reason:
            log_line += f' | vector branch: {vector_reason}'
        logger.info(log_line)
        return Response(self.get_serializer(notes, many=True).data)

    # GET /api/notes/public/{token}/
    @action(
        detail=False,
        methods=['get'],
        url_path='public/(?P<token>[^/.]+)',
        permission_classes=[permissions.AllowAny],
    )
    def public_view(self, request, token=None):
        limited = check_public_note_limit(request)
        if limited is not None:
            return limited
        try:
            note = Note.objects.get(public_token=token, is_public=True)
        except Note.DoesNotExist:
            exists = Note.objects.filter(public_token=token).only('pk', 'is_public').first()
            if exists:
                logger.warning(
                    'public note 404: token=%s exists (note=%s) but is_public=%s',
                    token,
                    exists.pk,
                    exists.is_public,
                )
            else:
                logger.warning('public note 404: token=%s not found', token)
            return Response(
                {'detail': _('Заметка не найдена или доступ закрыт.')},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(PublicNoteSerializer(note).data)
