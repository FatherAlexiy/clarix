from django.db import migrations


def verify_existing_users(apps, schema_editor):
    User = apps.get_model('users', 'CustomUser')
    User.objects.update(email_verified=True)


class Migration(migrations.Migration):
    dependencies = [
        ('users', '0007_customuser_email_verified_token_version'),
    ]

    operations = [
        migrations.RunPython(verify_existing_users, migrations.RunPython.noop),
    ]
