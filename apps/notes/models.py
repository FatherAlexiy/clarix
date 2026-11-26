import uuid

from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import SearchVectorField
from django.db import models
from pgvector.django import HnswIndex, VectorField

MAX_CONTENT_CHARS = 50_000  # Лимит длины заметки (символы HTML-содержимого)


class Note(models.Model):
    class AIStatus(models.TextChoices):
        PENDING = 'pending', 'Pending'
        PROCESSING = 'processing', 'Processing'
        DONE = 'done', 'Done'
        FAILED = 'failed', 'Failed'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='notes'
    )
    title = models.CharField(max_length=255)
    content = models.TextField()
    search_vector = SearchVectorField(null=True, blank=True)
    summary = models.TextField(null=True, blank=True)
    tags = ArrayField(base_field=models.CharField(max_length=50), default=list, blank=True, size=10)
    ai_status = models.CharField(max_length=20, choices=AIStatus.choices, default=AIStatus.PENDING)
    ai_error = models.CharField(max_length=255, null=True, blank=True)
    tags_with_emotions = models.JSONField(default=list, blank=True)
    embedding = VectorField(dimensions=384, null=True, blank=True)
    ai_started_at = models.DateTimeField(null=True, blank=True)
    is_public = models.BooleanField(default=False)
    public_token = models.UUIDField(default=uuid.uuid4, unique=True, null=True, blank=True)
    is_archived = models.BooleanField(default=False)
    archived_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', '-created_at']),
            models.Index(fields=['public_token']),
            models.Index(fields=['user', 'is_archived']),
            GinIndex(fields=['search_vector'], name='notes_search_vector_gin'),
            HnswIndex(
                name='notes_embedding_hnsw',
                fields=('embedding',),
                m=16,
                ef_construction=64,
                opclasses=['vector_cosine_ops'],
            ),
        ]

    def __str__(self):
        return self.title
