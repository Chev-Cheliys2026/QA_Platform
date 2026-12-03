from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("labs", "0002_labtemplateversion_skill_slug")]

    operations = [
        migrations.AddField(
            model_name="labtemplateversion",
            name="difficulty",
            field=models.CharField(
                choices=[
                    ("beginner", "Beginner"),
                    ("intermediate", "Intermediate"),
                    ("advanced", "Advanced"),
                ],
                default="beginner",
                max_length=16,
            ),
        ),
    ]
