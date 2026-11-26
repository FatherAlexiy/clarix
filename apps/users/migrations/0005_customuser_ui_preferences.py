from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('users', '0004_alter_customuser_username'),
    ]

    operations = [
        migrations.AddField(
            model_name='customuser',
            name='ui_preferences',
            field=models.JSONField(blank=True, default=dict),
        ),
    ]
