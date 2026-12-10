from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.db.models import F
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.generic import View

from cla_public.models import Ballot

from .forms import CustomVoteForm, CustomVoteProxyForm
from .models import Candidate, Election, VoteProxy, VoteUser


@method_decorator(login_required, "dispatch")
class AbstractCustomVoteView(View):
    def dispatch(self, request, *args, **kwargs):
        self.election = get_object_or_404(Election, uuid=kwargs["vote_uuid"])
        if not self.election.should_access_vote():
            return self.render_page("cla_customvotes/member/vote_closed.html")
        return super().dispatch(request, *args, **kwargs)

    def render_page(self, template, **extra):
        return render(self.request, template, {"active_navigation": "ca", "election": self.election, **extra})

    def render_already_vote(self):
        return self.render_page(
            "cla_customvotes/member/already_vote.html",
            proxy=self.election.proxies.filter(user=self.request.user, voted_on__isnull=True).first(),
        )


class ElectionVoteView(AbstractCustomVoteView):
    def get(self, req, vote_uuid):
        if self.election.did_user_vote(req.user):
            return self.render_already_vote()
        form = CustomVoteForm(candidates=self.election.candidates.all())
        return self.render_page("cla_customvotes/member/vote.html", form=form)

    def post(self, req, vote_uuid):
        election = self.election
        if election.did_user_vote(req.user):
            return self.render_already_vote()

        form = CustomVoteForm(req.POST, candidates=election.candidates.all())
        if not form.is_valid():
            return self.render_page("cla_customvotes/member/vote.html", form=form, scroll=True)

        # The form only accepts this election's candidates (or 0 = blank)
        candidate_pk = int(form.cleaned_data["vote1"])
        candidate = election.candidates.get(pk=candidate_pk) if candidate_pk else None
        try:
            with transaction.atomic():
                VoteUser.objects.create(vote=election, college=req.user.infos.college or "", user=req.user)
                if candidate:
                    Candidate.objects.filter(pk=candidate.pk).update(votes=F("votes") + 1)
                receipt = Ballot.cast(election, [str(candidate) if candidate else Ballot.BLANK])
        except IntegrityError:
            return self.render_already_vote()

        return self.render_page(
            "cla_customvotes/member/did_vote.html",
            receipts=[receipt],
            proxy=election.proxies.filter(user=req.user, voted_on__isnull=True).first(),
        )


class ElectionVoteProxyView(AbstractCustomVoteView):
    def get(self, req, vote_uuid):
        proxy = self.election.get_user_proxy(req.user)
        if proxy is None:
            return self.render_page("cla_customvotes/member/vote_noproxy.html")
        if proxy.voted_on:
            return self.render_already_vote()
        form = CustomVoteProxyForm(proxy=proxy, candidates=self.election.candidates.all())
        return self.render_page("cla_customvotes/member/vote_proxy.html", form=form, proxy=proxy)

    def post(self, req, vote_uuid):
        election = self.election
        proxy = election.get_user_proxy(req.user)
        if proxy is None:
            return self.render_page("cla_customvotes/member/vote_noproxy.html")
        if proxy.voted_on:
            return self.render_already_vote()

        candidates = list(election.candidates.all())
        form = CustomVoteProxyForm(req.POST, proxy=proxy, candidates=candidates)
        if not form.is_valid():
            return self.render_page("cla_customvotes/member/vote_proxy.html", form=form, proxy=proxy, scroll=True)

        with transaction.atomic():
            # Conditional update: only one concurrent submission can mark the proxy as used
            if not VoteProxy.objects.filter(pk=proxy.pk, voted_on__isnull=True).update(voted_on=timezone.now()):
                return self.render_already_vote()
            # One ballot per represented person, indistinguishable from an ordinary ballot
            receipts = []
            for candidate in candidates:
                count = form.get_vote_for(candidate)
                Candidate.objects.filter(pk=candidate.pk).update(votes=F("votes") + count)
                receipts += [Ballot.cast(election, [str(candidate)]) for _ in range(count)]
            receipts += [Ballot.cast(election, [Ballot.BLANK]) for _ in range(form.cleaned_data["vote_blank"])]

        return self.render_page("cla_customvotes/member/did_vote.html", receipts=receipts)
