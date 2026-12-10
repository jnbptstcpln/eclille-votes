import uuid

from django.db import migrations, models

from cla_public.models import new_receipt


def anonymise_condorcet_ballots(apps, schema_editor):
    """
    CondorcetBallot stored the voter next to their ranking (no ballot secrecy).
    Split each one into an emargement (VoteUser: who voted), an anonymous Ballot
    (what was voted) and a Receipt. None of the three is linked to another.
    """
    CondorcetBallot = apps.get_model("cla_ca", "CondorcetBallot")
    Candidate = apps.get_model("cla_ca", "Candidate")
    VoteUser = apps.get_model("cla_ca", "VoteUser")
    Ballot = apps.get_model("cla_public", "Ballot")
    Receipt = apps.get_model("cla_public", "Receipt")

    names = {c.pk: f"{c.first_name} {c.last_name}" for c in Candidate.objects.all()}
    ballots = list(CondorcetBallot.objects.all())
    VoteUser.objects.bulk_create(
        VoteUser(vote_id=b.election_id, college=b.college, user_id=b.user_id) for b in ballots
    )
    Ballot.objects.bulk_create(
        Ballot(
            id=uuid.uuid4(),
            election=f"ca-{b.election_id}",
            group=b.college,
            choices=[names[int(pk)] for pk in b.ranked_candidates if int(pk) in names],
        )
        for b in ballots
    )
    # Receipts nobody holds, so that voters == receipts == ballots on the public page
    Receipt.objects.bulk_create(Receipt(token=new_receipt(), election=f"ca-{b.election_id}") for b in ballots)


class Migration(migrations.Migration):

    dependencies = [
        ("cla_ca", "0005_auto_20260219_1254"),
        ("cla_public", "0001_ballot"),
    ]

    operations = [
        migrations.AddField(
            model_name="election",
            name="publish_ballots",
            field=models.BooleanField(
                default=False, verbose_name="Publier les bulletins anonymes (visibles après la fin du vote)"
            ),
        ),
        migrations.RunPython(anonymise_condorcet_ballots, elidable=False),
        migrations.AddConstraint(
            model_name="voteuser",
            constraint=models.UniqueConstraint(fields=("vote", "user"), name="ca_one_vote_per_user"),
        ),
        migrations.DeleteModel(name="CondorcetBallot"),
    ]
