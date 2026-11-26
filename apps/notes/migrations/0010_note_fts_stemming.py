from django.db import migrations


def _sql(config: str) -> str:
    return f"""
CREATE OR REPLACE FUNCTION notes_search_vector_update() RETURNS trigger AS $$
BEGIN
    NEW.search_vector :=
        setweight(to_tsvector('{config}', coalesce(NEW.title, '')), 'A') ||
        setweight(to_tsvector('{config}', coalesce(NEW.summary, '')), 'B') ||
        setweight(to_tsvector('{config}', array_to_string(NEW.tags, ' ')), 'B') ||
        setweight(to_tsvector('{config}', coalesce(NEW.content, '')), 'C');
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS notes_search_vector_trigger ON notes_note;

CREATE TRIGGER notes_search_vector_trigger
    BEFORE INSERT OR UPDATE OF title, summary, tags, content
    ON notes_note
    FOR EACH ROW EXECUTE FUNCTION notes_search_vector_update();

UPDATE notes_note SET search_vector =
    setweight(to_tsvector('{config}', coalesce(title, '')), 'A') ||
    setweight(to_tsvector('{config}', coalesce(summary, '')), 'B') ||
    setweight(to_tsvector('{config}', array_to_string(tags, ' ')), 'B') ||
    setweight(to_tsvector('{config}', coalesce(content, '')), 'C');
"""


def _apply(apps, schema_editor, config):
    if schema_editor.connection.vendor == 'postgresql':
        schema_editor.execute(_sql(config))


def _russian(apps, schema_editor):
    _apply(apps, schema_editor, 'russian')


def _simple(apps, schema_editor):
    _apply(apps, schema_editor, 'simple')


class Migration(migrations.Migration):
    dependencies = [
        ('notes', '0009_note_search_vector_ai_error'),
    ]

    operations = [
        migrations.RunPython(_russian, _simple),
    ]
