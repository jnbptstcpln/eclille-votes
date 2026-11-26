import hashlib
import json
from collections import Counter

from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views.generic import View

from cla_bdx.models import Campaign
from cla_bdx.models import Vote as BdxVote
from cla_ca.models import Election as CaElection
from cla_customvotes.models import Election as CustomElection

from .models import Ballot, Receipt


class AbstractPublicView(View):
    def context(self, context):
        context["active_navigation"] = context.get("active_navigation", "accueil")
        return context


class IndexPublicView(AbstractPublicView):
    def get(self, req):
        on_going_campaign = Campaign.objects.ongoing()
        on_going_campaign_vote = Campaign.objects.vote_ongoing()
        on_going_election = CaElection.objects.ongoing()

        return render(
            req,
            "cla_public/index.html",
            self.context(
                {
                    "on_going_campaign": on_going_campaign,
                    "on_going_campaign_vote": on_going_campaign_vote,
                    "on_going_election": on_going_election,
                }
            ),
        )


ELECTION_MODELS = {"bdx": BdxVote, "ca": CaElection, "vote": CustomElection}


class BallotBoardView(AbstractPublicView):
    """
    Public ballot box, once results are out. Two separate lists:
      - the receipts: each voter checks theirs is there (their ballot was counted);
      - the anonymous ballots: anyone can recount them.
    Nothing links a receipt to a ballot, so a receipt cannot prove how someone voted.
    Voters, receipts and ballots must be equally many.
    """

    def get(self, req, key):
        prefix, _, pk = key.partition("-")
        if prefix not in ELECTION_MODELS or not pk.isdigit():
            raise Http404()
        election = get_object_or_404(ELECTION_MODELS[prefix], pk=pk)

        context = {"election": election, "public": election.ballots_public()}
        if context["public"]:
            receipts = sorted(Receipt.objects.filter(election=key).values_list("token", flat=True))
            ballots = sorted(
                Ballot.objects.filter(election=key).values("group", "choices"),
                key=lambda b: (b["group"], b["choices"]),
            )
            voters = election.voter_count()
            data = {"election": str(election), "voters": voters, "receipts": receipts, "ballots": ballots}
            data["sha256"] = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()

            if req.GET.get("format") == "json":
                return JsonResponse(data, json_dumps_params={"ensure_ascii": False, "indent": 1})

            tally = None
            if not election.ranked:
                counts = Counter((b["group"], choice) for b in ballots for choice in b["choices"])
                tally = sorted(counts.items(), key=lambda item: (item[0][0], -item[1]))
            context |= data | {
                "tally": tally,
                "grouped": any(b["group"] for b in ballots),
                "consistent": data["voters"] == len(receipts) == len(ballots),
            }

        return render(req, "cla_public/ballots.html", self.context(context))
