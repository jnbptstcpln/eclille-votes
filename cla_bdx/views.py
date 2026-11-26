import collections

from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.db.models import F
from django.http.response import Http404
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.generic import View

from cla_bdx.forms import BdxVoteForm
from cla_bdx.models import Campaign, CampaignRegulation, List, VoteUser
from cla_public.models import Ballot
from cla_votes.utils import school_year_start


class AbstractBdxView(View):
    def context(self, context):
        context["active_navigation"] = context.get("active_navigation", "bdx")
        return context


class CurrentCampaignView(AbstractBdxView):
    def get(self, req):
        campaign_regulation = (
            CampaignRegulation.objects.filter(voted_on__gt=school_year_start()).order_by("voted_on").first()
        )
        current_campaigns = Campaign.objects.filter(starts_on__gt=school_year_start()).order_by("starts_on")
        on_going_campaigns = Campaign.objects.filter(starts_on__lt=timezone.now(), ends_on__gt=timezone.now())
        return render(
            req,
            "cla_bdx/public/current.html",
            self.context(
                {
                    "campaign_regulation": campaign_regulation,
                    "campaigns": current_campaigns,
                    "on_going_campaigns": on_going_campaigns,
                }
            ),
        )


class CampaignCalendarView(AbstractBdxView):
    def get(self, req, campaign_pk):
        campaign = get_object_or_404(Campaign, pk=campaign_pk)

        return render(
            req,
            "cla_bdx/public/calendar.ics",
            self.context({"campaign": campaign, "date_now": timezone.now()}),
            content_type="text/calendar",
        )


class LastCampaignView(AbstractBdxView):
    def get(self, req):
        campaigns = Campaign.objects.filter(starts_on__lt=school_year_start()).order_by("starts_on")

        campaigns_year = {}
        for campaign in campaigns:
            if campaigns_year.get(campaign.school_year) is None:
                campaigns_year[campaign.school_year] = []
            campaigns_year[campaign.school_year].append(campaign)

        campaigns_year_sorted = collections.OrderedDict(sorted(campaigns_year.items(), reverse=True))

        return render(
            req,
            "cla_bdx/public/last.html",
            self.context(
                {
                    "active_navigation": "archives",
                    "campaigns_year": campaigns_year_sorted,
                }
            ),
        )


@method_decorator(login_required, "dispatch")
class CampaignVoteView(AbstractBdxView):
    def dispatch(self, request, *args, **kwargs):
        campaign = Campaign.objects.vote_ongoing(kwargs["type"])
        if campaign is None or not campaign.should_display_vote():
            raise Http404()
        if not campaign.can_user_vote(request.user):
            return self.render_page("cla_bdx/member/access_refused.html", campaign)
        if campaign.did_user_vote(request.user):
            return self.render_page("cla_bdx/member/already_vote.html", campaign)
        self.campaign = campaign
        return super().dispatch(request, *args, **kwargs)

    def get(self, req, type):
        return self.render_page("cla_bdx/member/vote.html", self.campaign, form=BdxVoteForm(campaign=self.campaign))

    def post(self, req, type):
        campaign = self.campaign
        form = BdxVoteForm(req.POST, campaign=campaign)
        if not form.is_valid():
            return self.render_page("cla_bdx/member/vote.html", campaign, form=form)

        # The form only accepts this campaign's lists (or 0 = blank)
        list_pk = int(form.cleaned_data["vote"])
        chosen = campaign.lists.get(pk=list_pk) if list_pk else None
        try:
            with transaction.atomic():
                # Unique (vote, user): a concurrent second submission fails here and rolls back
                VoteUser.objects.create(vote=campaign.vote, user=req.user)
                if chosen:
                    List.objects.filter(pk=chosen.pk).update(votes_binary=F("votes_binary") + 1)
                receipt = Ballot.cast(campaign.vote, [chosen.name if chosen else Ballot.BLANK])
        except IntegrityError:
            return self.render_page("cla_bdx/member/already_vote.html", campaign)

        return self.render_page("cla_bdx/member/did_vote.html", campaign, receipts=[receipt])

    def render_page(self, template, campaign, **extra):
        return render(
            self.request,
            template,
            self.context({"campaign": campaign, "election": campaign.vote, **extra}),
        )


class CampaignVoteBoxView(AbstractBdxView):
    def get(self, req, campaign_pk):
        campaign = get_object_or_404(Campaign, pk=campaign_pk)
        campaign_type_display = campaign.type.upper()
        if campaign_type_display == "BDE_ENSCL":
            campaign_type_display = "ENSCL"
        return render(
            req,
            "components/box_election.svg",
            {"election": f"{campaign_type_display} {campaign.starts_on.year}"},
            content_type="image/svg+xml",
        )
