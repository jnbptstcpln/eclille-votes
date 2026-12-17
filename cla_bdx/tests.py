import hashlib
from datetime import timedelta

from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from cla_auth.models import UserInfos
from cla_public.models import Ballot, Receipt

from .models import Campaign, List, Vote, VoteUser


def make_user(name, cursus="G1"):
    user = User.objects.create(username=name)
    UserInfos.objects.create(user=user, promo=2030, cursus=cursus)
    return user


class BdxVoteTest(TestCase):
    def setUp(self):
        now = timezone.now()
        self.campaign = Campaign.objects.create(
            type="bde", starts_on=now - timedelta(days=3), ends_on=now + timedelta(days=3)
        )
        self.vote = Vote.objects.create(
            campaign=self.campaign,
            starts_on=now - timedelta(hours=1),
            ends_on=now + timedelta(hours=1),
            display_result_on=now + timedelta(hours=2),
        )
        self.liste = List.objects.create(campaign=self.campaign, name="Les Gentils")
        self.user = make_user("alice")
        self.client.force_login(self.user)

    def test_vote_records_counter_voter_and_anonymous_ballot(self):
        response = self.client.post("/election/bde", {"vote": self.liste.pk})
        ballot = Ballot.objects.get()
        self.assertContains(response, Receipt.objects.get().token)
        self.assertEqual(ballot.choices, ["Les Gentils"])
        self.assertEqual(ballot.election, self.vote.ballot_key)
        self.assertEqual(List.objects.get().votes_binary, 1)
        self.assertEqual(VoteUser.objects.get().user, self.user)
        # Secrecy and receipt-freeness: a ballot points to no voter and no receipt, a receipt to no ballot
        self.assertEqual({f.name for f in Ballot._meta.fields}, {"id", "election", "group", "choices"})
        self.assertEqual({f.name for f in Receipt._meta.fields}, {"token", "election"})

    def test_second_vote_is_refused(self):
        self.client.post("/election/bde", {"vote": 0})
        response = self.client.post("/election/bde", {"vote": self.liste.pk})
        self.assertTemplateUsed(response, "cla_bdx/member/already_vote.html")
        self.assertEqual(List.objects.get().votes_binary, 0)
        self.assertEqual(Ballot.objects.get().choices, [Ballot.BLANK])

    def test_database_forbids_double_vote(self):
        # What protects against two simultaneous submissions passing the "already voted?" check
        VoteUser.objects.create(vote=self.vote, user=self.user)
        with self.assertRaises(IntegrityError), transaction.atomic():
            VoteUser.objects.create(vote=self.vote, user=self.user)

    def test_other_school_cannot_vote(self):
        self.client.force_login(make_user("bob", cursus="IE1"))
        response = self.client.post("/election/bde", {"vote": self.liste.pk})
        self.assertTemplateUsed(response, "cla_bdx/member/access_refused.html")
        self.assertFalse(Ballot.objects.exists())

    def test_ballot_board_is_hidden_until_results(self):
        self.client.post("/election/bde", {"vote": self.liste.pk})
        token = Receipt.objects.get().token
        board = f"/bulletins/{self.vote.ballot_key}"
        self.assertNotContains(self.client.get(board), token)

        Vote.objects.filter(pk=self.vote.pk).update(ends_on=timezone.now(), display_result_on=timezone.now())
        self.assertContains(self.client.get(board), token)
        download = self.client.get(board + "?format=json")
        # The fingerprint shown on the page is `sha256sum` of the downloaded file
        self.assertContains(self.client.get(board), hashlib.sha256(download.content).hexdigest())
        data = download.json()
        self.assertEqual(data["voters"], 1)
        self.assertEqual(data["receipts"], [token])
        self.assertEqual(data["ballots"], [{"group": "", "choices": ["Les Gentils"]}])

    def test_campaign_without_vote_does_not_crash(self):
        Vote.objects.all().delete()
        self.assertFalse(Campaign.objects.get().should_display_vote())

    def test_stale_csrf_token_sends_back_to_the_form(self):
        from django.test import Client

        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        response = client.post("/election/bde", {"vote": self.liste.pk}, follow=True)
        self.assertEqual(response.redirect_chain, [("/election/bde", 302)])
        self.assertContains(response, "La page avait expiré")
        self.assertFalse(VoteUser.objects.exists())
