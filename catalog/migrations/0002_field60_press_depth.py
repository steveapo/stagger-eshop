"""Correct Field 60's press depth in databases seeded before the fix.

The seed once said "0.5 to 3.5 mm"; the shop claims 0.1 to 4.0 mm
everywhere else. Only that exact old text is replaced, so a description
an admin has since rewritten is left alone.
"""

from django.db import migrations

OLD = "0.5 to 3.5 mm"
NEW = "0.1 to 4.0 mm"


def fix_depth(apps, schema_editor):
    """Swap the old range for the new one in Field 60's description."""
    Product = apps.get_model("catalog", "Product")
    for product in Product.objects.filter(slug="field-60", description__contains=OLD):
        product.description = product.description.replace(OLD, NEW)
        product.save(update_fields=["description"])


class Migration(migrations.Migration):

    dependencies = [
        ("catalog", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(fix_depth, migrations.RunPython.noop),
    ]
