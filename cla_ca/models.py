import os
import uuid
from typing import TYPE_CHECKING

from django.contrib.auth.models import User
from django.db import models
from django.utils import timezone
from django.utils.text import slugify
from django_resized import ResizedImageField

from cla_auth.models import UserInfos
from cla_public.models import Ballot
from cla_votes.const import CURSUS_CENTRALE, CURSUS_ENSCL, CURSUS_ITEEM

if TYPE_CHECKING:
    from django.db.models.manager import RelatedManager


def schulze(labels, rankings):
    """
    Schulze method. `rankings` are ballots listing names best first; unranked names
    tie last, [] is a blank ballot. Returns (d, ranking):
      d[a][b]  = number of ballots preferring a to b,
      ranking  = [(rank, name, beaten)] where `beaten` is how many candidates `name` beats
                 by strongest path; rank 1 = Schulze winner(s), several rank-1 = tie.
    """
    d = {a: {b: 0 for b in labels} for a in labels}
    for ranking in rankings:
        pos = {name: i for i, name in enumerate(ranking)}
        for a in labels:
            for b in labels:
                if pos.get(a, len(ranking)) < pos.get(b, len(ranking)):
                    d[a][b] += 1
    # p[a][b] = strength of the strongest path from a to b (Floyd-Warshall variant)
    p = {a: {b: d[a][b] if d[a][b] > d[b][a] else 0 for b in labels} for a in labels}
    for i in labels:
        for j in labels:
            for k in labels:
                if len({i, j, k}) == 3:
                    p[j][k] = max(p[j][k], min(p[j][i], p[i][k]))
    beaten = {a: sum(p[a][b] > p[b][a] for b in labels) for a in labels}
    # Winners are beaten by nobody (there may be several: tie). The relation is transitive,
    # so anyone beaten has a smaller `beaten` than whoever beats them: counting extends it.
    rank = {
        a: 1 if not any(p[b][a] > p[a][b] for b in labels) else 1 + sum(beaten[o] > beaten[a] for o in labels)
        for a in labels
    }
    return d, sorted(((rank[a], a, beaten[a]) for a in labels), key=lambda r: r[0])


class FilePath:
    @classmethod
    def _path(cls, instance, pathlist, filename):
        ext = filename.split(".")[-1]
        filename = "{}-{}.{}".format(
            slugify(f"{instance.first_name} {instance.last_name}"),
            uuid.uuid4(),
            ext,
        )
        pathlist.append(filename)
        return os.path.join(*pathlist)

    @classmethod
    def photo(cls, instance, filename):
        return cls._path(instance, ["cla_ca", "photo"], filename)


class ElectionManager(models.Manager):
    def ongoing(self):
        return self.filter(starts_on__lt=timezone.now(), ends_on__gt=timezone.now()).last()


class Election(models.Model):
    votes: RelatedManager[VoteUser]
    candidates: RelatedManager[Candidate]

    objects = ElectionManager()

    VOTE_MODE_SIMPLE = "simple"
    VOTE_MODE_CONDORCET = "condorcet"
    VOTE_MODE_CHOICES = (
        (VOTE_MODE_SIMPLE, "Vote classique (2 voix)"),
        (VOTE_MODE_CONDORCET, "Vote Condorcet (Schulze)"),
    )

    class Meta:
        ordering = ("-starts_on",)
        verbose_name = "Election"

    starts_on = models.DateTimeField(verbose_name="Début de l'élection")
    ends_on = models.DateTimeField(verbose_name="Fin de l'élection")
    anticipated = models.BooleanField(verbose_name="Election anticipée", default=False)
    vote_mode = models.CharField(
        max_length=16,
        choices=VOTE_MODE_CHOICES,
        default=VOTE_MODE_SIMPLE,
        verbose_name="Mode de vote",
    )

    @property
    def school_year(self):
        if 1 <= self.starts_on.month < 9:
            return self.starts_on.year - 1
        return self.starts_on.year

    def should_display_vote(self):
        return self.starts_on <= timezone.now() < self.ends_on

    publish_ballots = models.BooleanField(
        default=False,
        verbose_name="Publier les bulletins anonymes (visibles après la fin du vote)",
    )

    @property
    def ranked(self):
        return self.vote_mode == self.VOTE_MODE_CONDORCET

    @property
    def ballot_key(self):
        return f"ca-{self.pk}"

    def ballots_public(self):
        return self.publish_ballots and self.ends_on <= timezone.now()

    def voter_count(self):
        return self.votes.count()

    def did_user_vote(self, user: User):
        return self.votes.filter(user=user).exists()

    @property
    def candidates_by_colleges(self):
        colleges = {}
        for college in UserInfos.Colleges.values:
            if college in UserInfos.DEPRECATED_COLLEGES:
                continue
            colleges[college] = {
                "candidates": Candidate.objects.filter(election=self, college=college).order_by(
                    "college", "first_name"
                ),
                "blank_votes": self.blank_votes(college),
                "total_votes": self.total_votes(college),
            }
        return colleges

    @property
    def candidates_by_colleges_result(self):
        colleges = {}
        for college in UserInfos.Colleges.values:
            if college in UserInfos.DEPRECATED_COLLEGES:
                continue
            colleges[college] = {
                "candidates": Candidate.objects.filter(election=self, college=college).order_by("-votes"),
                "blank_votes": self.blank_votes(college),
                "total_votes": self.total_votes(college),
            }
        return colleges

    @property
    def condorcet_results_by_college(self):
        results = {}
        for college in UserInfos.Colleges.values:
            if college in UserInfos.DEPRECATED_COLLEGES:
                continue
            labels = [str(c) for c in self.candidates.filter(college=college).order_by("first_name", "last_name")]
            rankings = [b.choices for b in Ballot.objects.filter(election=self.ballot_key, group=college)]
            result, error = None, None
            if not labels:
                error = "Aucun candidat."
            elif not rankings:
                error = "Aucun bulletin."
            elif len(set(labels)) != len(labels):
                error = "Deux candidats portent le même nom, résultat impossible à calculer."
            elif {name for r in rankings for name in r} - set(labels):
                error = "Des bulletins citent un candidat inconnu (candidat renommé ou supprimé ?)."
            else:
                d, ranking = schulze(labels, rankings)
                result = {
                    "winners": [name for rank, name, _ in ranking if rank == 1],
                    "ranking": ranking,
                    "columns": labels,
                    "rows": [{"candidate": a, "counts": [None if a == b else d[a][b] for b in labels]} for a in labels],
                }
            results[college] = {"ballots": len(rankings), "result": result, "error": error}
        return results

    def get_computed_user_college(self, user: User):
        infos = user.infos  # ty: ignore[missing-attribute]  (reverse one-to-one on Django's User)
        return infos.college_before if self.anticipated else infos.college

    def blank_votes(self, college):
        total = self.votes.filter(college=college).count() * 2
        for candidate in self.candidates.filter(college=college):
            total -= candidate.votes
        return total

    def total_votes(self, college=None):
        if college is not None:
            return self.votes.filter(college=college).count() * 2
        return self.votes.count() * 2

    def total_voters(self):
        return self.votes.count()

    @property
    def participation_stats(self):
        participation_stats = {c: 0 for c in CURSUS_ITEEM + CURSUS_CENTRALE + CURSUS_ENSCL}

        total = 0
        for c in participation_stats:
            count = self.votes.filter(user__infos__cursus=c).count()
            participation_stats[c] = count
            total += count
        participation_stats["Autre"] = self.total_votes() // 2 - total

        return participation_stats

    def __str__(self):
        return f"Elections CA {self.school_year}/{self.school_year + 1}"


class Candidate(models.Model):
    class Meta:
        verbose_name = "Candidat"
        # ordering = "college", "last_name"

    election = models.ForeignKey(Election, related_name="candidates", on_delete=models.CASCADE)
    first_name = models.CharField(max_length=100, verbose_name="Prénom")
    last_name = models.CharField(max_length=100, verbose_name="Nom")
    cover_letter = models.TextField(verbose_name="Lettre de motivation")
    college = models.CharField(
        max_length=16,
        choices=UserInfos.Colleges.choices,
        verbose_name="Collège électoral",
    )
    photo = ResizedImageField(
        size=[300, 300],
        quality=80,
        upload_to=FilePath.photo,
        force_format="JPEG",
        null=True,
        blank=True,
    )
    votes = models.IntegerField(default=0)

    def __str__(self):
        return f"{self.first_name} {self.last_name}"


class VoteUser(models.Model):
    class Meta:
        verbose_name = "Vote Elections CA"
        constraints = [models.UniqueConstraint(fields=["vote", "user"], name="ca_one_vote_per_user")]

    vote = models.ForeignKey(Election, related_name="votes", on_delete=models.CASCADE)
    college = models.CharField(max_length=16, choices=UserInfos.Colleges.choices)
    user = models.ForeignKey(User, related_name="votes_ca", on_delete=models.CASCADE)
    voted_on = models.DateTimeField(auto_now=True, null=True)
