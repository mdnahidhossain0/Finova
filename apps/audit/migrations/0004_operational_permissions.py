from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("audit", "0003_operationalrun_ordering")]
    operations = [migrations.AlterModelOptions(name="operationalrun", options={"ordering": ("-created_at",), "permissions": [("run_experiments", "Can run security experiments"), ("view_recovery_status", "Can view recovery status")]})]
