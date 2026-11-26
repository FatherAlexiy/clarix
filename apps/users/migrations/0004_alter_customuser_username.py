from django.db import migrations, models


_DROP_CONSTRAINT_SQL = """
SELECT conname FROM pg_constraint
WHERE conrelid = 'users_customuser'::regclass AND contype = 'u'
  AND conkey = ARRAY[(
    SELECT attnum FROM pg_attribute
    WHERE attrelid = 'users_customuser'::regclass AND attname = 'username'
  )]::smallint[];
"""


def _drop_username_unique(apps, schema_editor):
    if schema_editor.connection.vendor != 'postgresql':
        return
    with schema_editor.connection.cursor() as cur:
        cur.execute(_DROP_CONSTRAINT_SQL)
        for (conname,) in cur.fetchall():
            cur.execute(f'ALTER TABLE users_customuser DROP CONSTRAINT "{conname}"')

        cur.execute(
            'SELECT indexname FROM pg_indexes '
            "WHERE tablename = 'users_customuser' "
            "AND indexdef ILIKE 'CREATE UNIQUE%username%'"
        )
        for (indexname,) in cur.fetchall():
            cur.execute(f'DROP INDEX IF EXISTS "{indexname}"')


class Migration(migrations.Migration):
    dependencies = [
        ('users', '0003_alter_customuser_managers'),
    ]

    operations = [
        migrations.RunPython(_drop_username_unique, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='customuser',
            name='username',
            field=models.CharField(blank=True, max_length=150, null=True, unique=False),
        ),
    ]
