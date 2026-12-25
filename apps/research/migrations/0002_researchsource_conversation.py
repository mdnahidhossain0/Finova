from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [("assistant", "0001_initial"), ("research", "0001_initial")]
    operations = [migrations.AddField(model_name="researchsource", name="conversation", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="sources", to="assistant.conversation"))]
