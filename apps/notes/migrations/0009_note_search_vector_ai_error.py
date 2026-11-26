import django.contrib.postgres.indexes
import django.contrib.postgres.search
from django.db import migrations, models

_SEARCH_VECTOR_SQL = """
CREATE OR REPLACE FUNCTION notes_search_vector_update() RETURNS trigger AS $$
BEGIN
    NEW.search_vector :=
        setweight(to_tsvector('simple', coalesce(NEW.title, '')), 'A') ||
        setweight(to_tsvector('simple', coalesce(NEW.summary, '')), 'B') ||
        setweight(to_tsvector('simple', array_to_string(NEW.tags, ' ')), 'B') ||
        setweight(to_tsvector('simple', coalesce(NEW.content, '')), 'C');
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER notes_search_vector_trigger
    BEFORE INSERT OR UPDATE OF title, summary, tags, content
    ON notes_note
    FOR EACH ROW EXECUTE FUNCTION notes_search_vector_update();

UPDATE notes_note SET search_vector =
    setweight(to_tsvector('simple', coalesce(title, '')), 'A') ||
    setweight(to_tsvector('simple', coalesce(summary, '')), 'B') ||
    setweight(to_tsvector('simple', array_to_string(tags, ' ')), 'B') ||
    setweight(to_tsvector('simple', coalesce(content, '')), 'C');
"""

_DROP_TRIGGER_SQL = """
DROP TRIGGER IF EXISTS notes_search_vector_trigger ON notes_note;
DROP FUNCTION IF EXISTS notes_search_vector_update();
"""


def _create_trigger(apps, schema_editor):
    if schema_editor.connection.vendor == 'postgresql':
        schema_editor.execute(_SEARCH_VECTOR_SQL)


def _drop_trigger(apps, schema_editor):
    if schema_editor.connection.vendor == 'postgresql':
        schema_editor.execute(_DROP_TRIGGER_SQL)


class Migration(migrations.Migration):
    dependencies = [
        ('notes', '0008_note_notes_embedding_hnsw'),
    ]

    operations = [
        migrations.AddField(
            model_name='note',
            name='ai_error',
            field=models.CharField(blank=True, max_length=255, null=True),
        ),
        migrations.AddField(
            model_name='note',
            name='search_vector',
            field=django.contrib.postgres.search.SearchVectorField(blank=True, null=True),
        ),
        migrations.AddIndex(
            model_name='note',
            index=django.contrib.postgres.indexes.GinIndex(
                fields=['search_vector'], name='notes_search_vector_gin'
            ),
        ),
        migrations.RunPython(_create_trigger, _drop_trigger),
    ]
