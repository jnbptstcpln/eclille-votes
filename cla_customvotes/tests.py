from datetime import timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from cla_auth.models import UserInfos
from cla_public.models import Ballot, Receipt

from .models import Candidate, Election, VoteProxy


class ProxyVoteTest(TestCase):
    def setUp(self):
        now = timezone.now()
        self.election = Election.objects.create(
            name="AG",
            is_active=True,
            starts_on=now - timedelta(hours=1),
            ends_on=now + timedelta(hours=1),
        )
        self.alice = Candidate.objects.create(election=self.election, first_name="Alice", last_name="A")
        user = User.objects.create(username="holder")
        UserInfos.objects.create(user=user, promo=1990, cursus="OTHER")  # no college: used to crash
        VoteProxy.objects.create(vote=self.election, user=user, names="Paul\nJacques\n\nPierre")
        self.client.force_login(user)
        self.url = f"/votes/{self.election.uuid}"

    def test_own_vote_without_college(self):
        self.client.post(self.url, {"vote1": self.alice.pk})
        self.assertEqual(Candidate.objects.get().votes, 1)

    def test_proxy_votes_are_split_and_counted_once(self):
        data = {f"vote_{self.alice.pk}": 2, "vote_blank": 1}
        first = self.client.post(self.url + "/procurations", data)
        response = self.client.post(self.url + "/procurations", data)
        self.assertTemplateUsed(response, "cla_customvotes/member/already_vote.html")
        self.assertEqual(Candidate.objects.get().votes, 2)
        # One ordinary-looking ballot per represented person, and one receipt each
        self.assertEqual(sorted(b.choices for b in Ballot.objects.all()), [["Alice A"], ["Alice A"], [Ballot.BLANK]])
        for receipt in Receipt.objects.all():
            self.assertContains(first, receipt.token)
        self.assertEqual(Election.objects.get().voter_count(), 3)

    def test_proxy_votes_must_add_up(self):
        self.client.post(self.url + "/procurations", {f"vote_{self.alice.pk}": 1, "vote_blank": 1})
        self.assertEqual(Candidate.objects.get().votes, 0)

    def test_bad_uuid_is_404(self):
        self.assertEqual(self.client.get("/votes/not-a-uuid").status_code, 404)
