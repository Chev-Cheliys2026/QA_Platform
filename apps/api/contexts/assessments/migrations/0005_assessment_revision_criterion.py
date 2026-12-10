from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("assessments", "0004_report_similarity")]

    operations = [
        migrations.AddField(
            model_name="assessment",
            name="revision_criterion",
            field=models.CharField(max_length=64, blank=True, default=""),
        ),
    ]
