import re
import uuid

import nh3
from rest_framework import serializers

from .models import MAX_CONTENT_CHARS, Note

_CONTROL_CHARS_RE = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]')

ALLOWED_HTML_TAGS = {
    'p',
    'br',
    'strong',
    'em',
    'u',
    's',
    'code',
    'pre',
    'blockquote',
    'h1',
    'h2',
    'h3',
    'ul',
    'ol',
    'li',
    'mark',
    'hr',
    'a',
    'img',
}
ALLOWED_HTML_ATTRS = {
    '*': {'class'},
    'a': {'href', 'title', 'target'},
    'img': {'src', 'alt', 'title'},
    'code': {'class'},
}


class PublicNoteSerializer(serializers.ModelSerializer):
    """Публичный эндпоинт: только контент, без user/public_token/is_archived/ai_*."""

    class Meta:
        model = Note
        fields = [
            'title',
            'content',
            'summary',
            'tags',
            'tags_with_emotions',
            'created_at',
            'updated_at',
        ]


class NoteSerializer(serializers.ModelSerializer):
    content = serializers.CharField(max_length=MAX_CONTENT_CHARS)

    class Meta:
        model = Note
        fields = [
            'id',
            'user',
            'title',
            'content',
            'summary',
            'tags',
            'tags_with_emotions',
            'ai_status',
            'ai_error',
            'is_public',
            'public_token',
            'is_archived',
            'archived_at',
            'created_at',
            'updated_at',
        ]
        read_only_fields = [
            'id',
            'user',
            'summary',
            'tags',
            'tags_with_emotions',
            'ai_status',
            'ai_error',
            'public_token',
            'archived_at',
            'created_at',
            'updated_at',
        ]

    def validate_title(self, value):
        return _CONTROL_CHARS_RE.sub('', value)

    def validate_content(self, value):
        value = _CONTROL_CHARS_RE.sub('', value)
        return nh3.clean(
            value,
            tags=ALLOWED_HTML_TAGS,
            attributes=ALLOWED_HTML_ATTRS,
            generic_attribute_prefixes={'data-'},  # data-* от TaskItem/Highlight
            url_schemes={'http', 'https', 'mailto'},
            link_rel='noopener noreferrer',
        )

    def update(self, instance, validated_data):
        # Ротация public_token при повторном включении публичности — старая ссылка умирает
        if validated_data.get('is_public') and not instance.is_public:
            validated_data['public_token'] = uuid.uuid4()
        return super().update(instance, validated_data)

    def create(self, validated_data):
        validated_data['user'] = self.context['request'].user
        return super().create(validated_data)
