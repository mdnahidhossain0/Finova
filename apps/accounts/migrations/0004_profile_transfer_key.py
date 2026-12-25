import uuid

import apps.accounts.models
from django.db import migrations, models


def create_profiles_and_transfer_keys(apps, schema_editor):
    User = apps.get_model("accounts", "User")
    Profile = apps.get_model("accounts", "Profile")
    for user in User.objects.iterator():
        profile, _ = Profile.objects.get_or_create(user_id=user.pk)
        profile.transfer_key = f"AW-{uuid.uuid4().hex[:16].upper()}"
        profile.save(update_fields=("transfer_key",))


class Migration(migrations.Migration):
    atomic = False
    dependencies = [("accounts", "0003_profile")]

    operations = [
        migrations.AddField(
            model_name="profile",
            name="transfer_key",
            field=models.CharField(blank=True, max_length=35, null=True),
        ),
        migrations.RunPython(create_profiles_and_transfer_keys, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="profile",
            name="transfer_key",
            field=models.CharField(default=apps.accounts.models.generate_transfer_key, editable=False, max_length=35, unique=True),
        ),
    ]
