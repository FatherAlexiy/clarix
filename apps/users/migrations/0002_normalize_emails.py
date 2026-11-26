from django.db import migrations


def normalize_emails(apps, schema_editor):
    User = apps.get_model('users', 'CustomUser')
    seen = set()
    for user in User.objects.all().order_by('date_joined', 'pk').iterator():
        normalized = (user.email or '').strip().lower()
        if not normalized:
            continue
        if normalized in seen:
            continue
        seen.add(normalized)
        if user.email != normalized:
            user.email = normalized
            user.save(update_fields=['email'])


class Migration(migrations.Migration):
    dependencies = [
        ('users', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(normalize_emails, migrations.RunPython.noop),
    ]
