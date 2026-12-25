from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("wallet", "0002_wallet_reservations")]
    operations = [migrations.AlterModelOptions(name="walletaccount", options={"permissions": [("issue_simulated_funds", "Can issue simulated funds")]})]
