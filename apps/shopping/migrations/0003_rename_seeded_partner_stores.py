from django.db import migrations


def rename_seeded_stores(apps, schema_editor):
    catalog_item = apps.get_model("shopping", "CatalogItem")
    replacements = {
        "Mock US Store": "US Partner Store",
        "Mock Dhaka Store": "Dhaka Partner Store",
        "Mock China Store": "China Partner Store",
    }
    for old_name, new_name in replacements.items():
        catalog_item.objects.filter(seller=old_name).update(seller=new_name)


class Migration(migrations.Migration):
    dependencies = [("shopping", "0002_source_and_order_state")]

    operations = [migrations.RunPython(rename_seeded_stores, migrations.RunPython.noop)]
