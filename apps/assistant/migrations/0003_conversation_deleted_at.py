from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("assistant", "0002_partnerapp_message_deleted_at")]

    operations = [
        migrations.AddField(
            model_name="conversation",
            name="deleted_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
