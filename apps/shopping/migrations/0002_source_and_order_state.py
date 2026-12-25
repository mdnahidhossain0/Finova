from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("shopping", "0001_initial")]
    operations = [
        migrations.AddField(model_name="catalogitem", name="source_url", field=models.URLField(blank=True, max_length=1000)),
        migrations.AddField(model_name="catalogitem", name="checkout_supported", field=models.BooleanField(default=True)),
        migrations.AddField(model_name="mockorder", name="provider_state", field=models.CharField(choices=[("COMPLETED", "Completed"), ("DIRECT_LINK", "Direct Link"), ("RECONCILIATION", "Reconciliation")], default="COMPLETED", max_length=20)),
        migrations.AddField(model_name="mockorder", name="receipt", field=models.JSONField(default=dict)),
        migrations.AddField(model_name="mockorder", name="direct_url", field=models.URLField(blank=True, max_length=1000)),
    ]
