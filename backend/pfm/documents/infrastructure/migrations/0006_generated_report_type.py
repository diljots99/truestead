import json
from pathlib import Path

from django.db import migrations


def load_document_types(apps, schema_editor):
    """Add the F11 `generated_report` kind to households created before it existed."""
    path = Path(__file__).resolve().parents[2] / "domain" / "reference" / "document_types_v1.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    model = apps.get_model("documents", "DocumentType")
    for row in data["types"]:
        model.objects.update_or_create(
            code=row["code"], defaults={**row, "dataset_version": data["dataset_version"]}
        )


class Migration(migrations.Migration):

    dependencies = [
        ("documents", "0005_backup_tables"),
    ]

    operations = [
        migrations.RunPython(load_document_types, migrations.RunPython.noop),
    ]
