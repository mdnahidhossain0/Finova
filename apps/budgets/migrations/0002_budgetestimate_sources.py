from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("budgets", "0001_initial"), ("research", "0002_researchsource_conversation")]
    operations = [migrations.AddField(model_name="budgetestimate", name="sources", field=models.ManyToManyField(blank=True, related_name="estimates", to="research.researchsource"))]
