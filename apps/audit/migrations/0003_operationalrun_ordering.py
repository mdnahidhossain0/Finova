from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("audit", "0002_operationalrun")]
    operations = [migrations.AlterModelOptions(name="operationalrun", options={"ordering": ("-created_at",)})]
