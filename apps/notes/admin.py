from django.contrib import admin

from .models import Note


@admin.register(Note)
class NoteAdmin(admin.ModelAdmin):
    list_display = ('title', 'user', 'ai_status', 'is_public', 'is_archived', 'created_at')
    list_filter = ('ai_status', 'is_public', 'is_archived')
    search_fields = ('title', 'user__email')
    date_hierarchy = 'created_at'
    readonly_fields = (
        'search_vector',
        'summary',
        'tags',
        'tags_with_emotions',
        'embedding',
        'ai_error',
        'ai_started_at',
        'public_token',
    )
