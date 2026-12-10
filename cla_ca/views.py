from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.db.models import F
from django.http.response import Http404
from django.shortcuts import get_object_or_404, render
from django.utils.decorators import method_decorator
from django.views.generic import View

from cla_public.models import Ballot

from .forms import CaCondorcetVoteForm, CaVoteForm
from .models import Candidate, Election, VoteUser


class AbstractCaView(View):
    def context(self, context):
        context["active_navigation"] = context.get("active_navigation", "ca")
        return context


@method_decorator(login_required, "dispatch")
class ElectionVoteView(AbstractCaView):
    def dispatch(self, request, *args, **kwargs):
        election = Election.objects.ongoing()
        if election is None:
            raise Http404()
        if election.did_user_vote(request.user):
            return self.render_page("cla_ca/member/already_vote.html", election)
        college = election.get_computed_user_college(request.user)
        if not college:
            return self.render_page("cla_ca/member/access_refused.html", election)
        self.election, self.college = election, college
        self.candidates = list(election.candidates.filter(college=college))
        return super().dispatch(request, *args, **kwargs)

    def get(self, req):
        return self.render_form(self.make_form())

    def post(self, req):
        form = self.make_form(req.POST)
        if not form.is_valid():
            return self.render_form(form, scroll=True)

        names = {c.pk: str(c) for c in self.candidates}
        if self.election.ranked:
            picked = []
            choices = [names[pk] for pk in form.get_ranked_candidates()]  # [] = blank
        else:
            picked = [int(form.cleaned_data["vote1"]), int(form.cleaned_data["vote2"])]  # 0 = blank
            choices = [names[pk] if pk else Ballot.BLANK for pk in picked]

        try:
            with transaction.atomic():
                # Unique (vote, user): a concurrent second submission fails here and rolls back
                VoteUser.objects.create(vote=self.election, college=self.college, user=req.user)
                Candidate.objects.filter(pk__in=[pk for pk in picked if pk]).update(votes=F("votes") + 1)
                receipt = Ballot.cast(self.election, choices, group=self.college)
        except IntegrityError:
            return self.render_page("cla_ca/member/already_vote.html", self.election)

        return self.render_page("cla_ca/member/did_vote.html", self.election, receipts=[receipt])

    def make_form(self, data=None):
        form_class = CaCondorcetVoteForm if self.election.ranked else CaVoteForm
        return form_class(data, candidates=self.candidates)

    def render_form(self, form, **extra):
        condorcet_fields = None
        if self.election.ranked:
            condorcet_fields = {c.pk: form[f"rank_{c.pk}"] for c in self.candidates}
        return self.render_page(
            "cla_ca/member/vote.html",
            self.election,
            form=form,
            voting_college=self.college,
            condorcet_fields=condorcet_fields,
            **extra,
        )

    def render_page(self, template, election, **extra):
        return render(self.request, template, self.context({"election": election, **extra}))


class ElectionVoteBoxView(AbstractCaView):
    def get(self, req, election_pk):
        campaign = get_object_or_404(Election, pk=election_pk)
        return render(
            req,
            "components/box_election.svg",
            {"election": f"CA {campaign.starts_on.year}"},
            content_type="image/svg+xml",
        )
