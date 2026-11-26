from django.db import migrations

CYR_UPPER = 'АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ'
CYR_LOWER = 'абвгдеёжзийклмнопрстуфхцчшщъыьэюя'


def _sql(config: str) -> str:
    return f"""
CREATE OR REPLACE FUNCTION notes_search_vector_update() RETURNS trigger AS $$
BEGIN
    NEW.search_vector :=
        setweight(to_tsvector('{config}', notes_lower_ci(coalesce(NEW.title, ''))), 'A') ||
        setweight(to_tsvector('{config}', notes_lower_ci(coalesce(NEW.summary, ''))), 'B') ||
        setweight(to_tsvector('{config}', notes_lower_ci(array_to_string(NEW.tags, ' '))), 'B') ||
        setweight(to_tsvector('{config}', notes_lower_ci(coalesce(NEW.content, ''))), 'C');
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION notes_lower_ci(text) RETURNS text AS $$
    SELECT lower(translate($1, '{CYR_UPPER}', '{CYR_LOWER}'))
$$ LANGUAGE sql IMMUTABLE;

DROP TRIGGER IF EXISTS notes_search_vector_trigger ON notes_note;

CREATE TRIGGER notes_search_vector_trigger
    BEFORE INSERT OR UPDATE OF title, summary, tags, content
    ON notes_note
    FOR EACH ROW EXECUTE FUNCTION notes_search_vector_update();

UPDATE notes_note SET search_vector =
    setweight(to_tsvector('{config}', notes_lower_ci(coalesce(title, ''))), 'A') ||
    setweight(to_tsvector('{config}', notes_lower_ci(coalesce(summary, ''))), 'B') ||
    setweight(to_tsvector('{config}', notes_lower_ci(array_to_string(tags, ' '))), 'B') ||
    setweight(to_tsvector('{config}', notes_lower_ci(coalesce(content, ''))), 'C');
"""


def apply_lower_trigger(apps, schema_editor):
    if schema_editor.connection.vendor != 'postgresql':
        return
    with schema_editor.connection.cursor() as cur:
        cur.execute(_sql('russian'))


def reverse_noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ('notes', '0011_note_ai_started_at'),
    ]

    operations = [
        migrations.RunPython(apply_lower_trigger, reverse_noop),
    ]
