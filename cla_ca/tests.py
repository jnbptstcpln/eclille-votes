from django.contrib.auth.models import User
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from cla_auth.models import UserInfos
from cla_public.models import Ballot, Receipt

from .models import Candidate, Election, VoteUser, schulze


class SchulzeTest(SimpleTestCase):
    def test_wikipedia_example(self):
        # https://en.wikipedia.org/wiki/Schulze_method#Example : winner E, order E > A > C > B > D
        groups = [
            (5, "ACBED"),
            (5, "ADECB"),
            (8, "BEDAC"),
            (3, "CABED"),
            (7, "CAEBD"),
            (2, "CBADE"),
            (7, "DCEBA"),
            (8, "EBADC"),
        ]
        rankings = [list(order) for count, order in groups for _ in range(count)]
        d, ranking = schulze(list("ABCDE"), rankings)
        self.assertEqual(d["A"]["B"], 20)
        self.assertEqual([name for _, name, _ in ranking], list("EACBD"))
        self.assertEqual([rank for rank, _, _ in ranking], [1, 2, 3, 4, 5])

    def test_tie_is_reported_not_broken_at_random(self):
        _, ranking = schulze(["A", "B"], [["A", "B"], ["B", "A"]])
        self.assertEqual({(rank, name) for rank, name, _ in ranking}, {(1, "A"), (1, "B")})

    def test_blank_and_partial_ballots(self):
        # [] is blank: no preference; unranked candidates tie last
        d, ranking = schulze(["A", "B", "C"], [[], ["B"], ["B"], ["A", "C", "B"]])
        self.assertEqual(d["B"]["A"], 2)
        self.assertEqual(d["A"]["B"], 1)
        self.assertEqual(ranking[0][:2], (1, "B"))


class CaVoteTest(TestCase):
    def setUp(self):
        now = timezone.now()
        self.election = Election.objects.create(
            starts_on=now - timezone.timedelta(hours=1), ends_on=now + timezone.timedelta(hours=1)
        )
        self.user = User.objects.create(username="alice")
        self.college = UserInfos.objects.create(user=self.user, promo=2030, cursus="G1").college
        self.a, self.b = [
            Candidate.objects.create(
                election=self.election, first_name=n, last_name="X", cover_letter="", college=self.college
            )
            for n in "AB"
        ]
        self.client.force_login(self.user)

    def test_simple_vote(self):
        response = self.client.post("/election/ca", {"vote1": self.a.pk, "vote2": 0})
        self.assertContains(response, Receipt.objects.get().token)
        self.assertEqual(Ballot.objects.get().choices, ["A X", Ballot.BLANK])
        self.assertEqual([c.votes for c in Candidate.objects.order_by("first_name")], [1, 0])

    def test_simple_vote_same_candidate_twice_refused(self):
        self.client.post("/election/ca", {"vote1": self.a.pk, "vote2": self.a.pk})
        self.assertFalse(VoteUser.objects.exists())

    def test_condorcet_vote_is_anonymous_and_counted(self):
        Election.objects.update(vote_mode=Election.VOTE_MODE_CONDORCET)
        self.client.post("/election/ca", {f"rank_{self.a.pk}": 2, f"rank_{self.b.pk}": 1})
        self.assertEqual(Ballot.objects.get().choices, ["B X", "A X"])
        self.assertTrue(Election.objects.get().did_user_vote(self.user))
        result = Election.objects.get().condorcet_results_by_college[self.college]["result"]
        self.assertEqual(result["winners"], ["B X"])

    def test_user_without_college_is_refused(self):
        UserInfos.objects.filter(user=self.user).update(cursus="OTHER", promo=1990)
        response = self.client.post("/election/ca", {"vote1": 0, "vote2": 0})
        self.assertTemplateUsed(response, "cla_ca/member/access_refused.html")
