import secrets
import uuid

from django.db import models


def new_receipt():
    # 64 random bits, e.g. "3f9a-0c41-b7e2-d815"
    return "-".join(secrets.token_hex(2) for _ in range(4))


class Receipt(models.Model):
    """
    Proof that a voter's ballot went into the ballot box, and nothing more.

    Receipts and ballots are stored in two separate tables with no link between them
    (random primary keys, no timestamps). A voter can check their receipt is published,
    but cannot show anybody *what* they voted: a receipt is worthless to a vote buyer.
    """

    class Meta:
        verbose_name = "Reçu"

    token = models.CharField(primary_key=True, max_length=19, default=new_receipt, editable=False)
    # "<app prefix>-<election pk>", see the `ballot_key` property of each election model
    election = models.CharField(max_length=64, db_index=True)


class Ballot(models.Model):
    """Anonymous ballot ("bulletin dans l'urne"): one per voice, linked to no voter and no receipt."""

    class Meta:
        verbose_name = "Bulletin"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    election = models.CharField(max_length=64, db_index=True)
    # Electoral college (CA), empty otherwise
    group = models.CharField(max_length=16, blank=True)
    # What the voter chose, as displayed to them ("Blanc" for a blank vote).
    # Order matters for ranked ballots (Condorcet): best first, [] = blank.
    choices = models.JSONField()

    BLANK = "Blanc"

    @classmethod
    def cast(cls, election, choices, group=""):
        """Put a ballot in the box and return the voter's receipt. Call inside the vote's transaction."""
        cls.objects.create(election=election.ballot_key, choices=choices, group=group or "")
        return Receipt.objects.create(election=election.ballot_key).token
