from django.db import migrations


def forget_enscl(apps, schema_editor):
    # Permissions and admin log entries cascade from the content types
    apps.get_model("contenttypes", "ContentType").objects.filter(app_label="cla_enscl").delete()


class Migration(migrations.Migration):
    """The cla_enscl app (2021 ENSCL election) was removed: drop its tables and leftovers."""

    dependencies = [
        ("cla_public", "0001_ballot"),
        ("contenttypes", "0002_remove_content_type_name"),
    ]

    operations = [
        migrations.RunSQL(
            [
                "DROP TABLE IF EXISTS cla_enscl_uservote",
                "DROP TABLE IF EXISTS cla_enscl_user",
                "DROP TABLE IF EXISTS cla_enscl_election",
                "DELETE FROM django_migrations WHERE app = 'cla_enscl'",
            ],
            elidable=True,
        ),
        migrations.RunPython(forget_enscl, elidable=True),
    ]
