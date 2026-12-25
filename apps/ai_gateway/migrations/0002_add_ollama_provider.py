from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("ai_gateway", "0001_initial")]
    operations = [migrations.AlterField(model_name="aiproviderconfig", name="provider", field=models.CharField(choices=[("GEMINI", "Gemini"), ("GROQ", "Groq"), ("OPENAI", "Openai"), ("OPENAI_COMPATIBLE", "Openai Compatible"), ("OLLAMA", "Ollama")], max_length=30))]
