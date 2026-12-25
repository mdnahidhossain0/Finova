from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("agentguard", "0001_initial")]
    operations = [
        migrations.AlterModelOptions(
            name="conditionalpayment",
            options={"permissions": [("resolve_dispute", "Can resolve disputes")]},
        )
    ]
