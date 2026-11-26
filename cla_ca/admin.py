from django.contrib import admin
from django.template.loader import render_to_string
from django.utils.timezone import localtime

from cla_votes.utils import admin_link

from .models import Candidate, Election


@admin.register(Election)
class CampaignAdmin(admin.ModelAdmin):
    class CandidateInline(admin.StackedInline):
        fields = ["first_name", "last_name", "college", "cover_letter", "photo"]
        model = Candidate

    fields = (
        "election_school_year",
        ("starts_on", "ends_on"),
        "anticipated",
        "vote_mode",
        "publish_ballots",
        "vote_link",
        "ballots_link",
        "vote_result",
        "vote_participation_stats",
    )
    readonly_fields = ["vote_link", "ballots_link", "vote_result", "vote_participation_stats", "election_school_year"]
    list_display = ("election_label", "election_school_year", "election_start")
    ordering = ("-starts_on",)
    inlines = [
        CandidateInline,
    ]

    @admin.display(description="Election CA")
    def election_label(self, obj: Election):
        return f"Election CA {localtime(obj.starts_on):%m/%Y}"

    @admin.display(description="Année scolaire")
    def election_school_year(self, obj: Election):
        return f"{obj.school_year}/{obj.school_year + 1}"

    @admin.display(description="Début")
    def election_start(self, obj: Election):
        return f"{localtime(obj.starts_on):%d/%m/%Y}"

    @admin.display(description="Lien vers la page de vote")
    def vote_link(self, obj: Election):
        return admin_link("cla_ca:vote")

    @admin.display(description="Lien vers les bulletins publics")
    def ballots_link(self, obj: Election):
        if not obj.pk:
            return ""
        return admin_link("cla_public:ballots", obj.ballot_key)

    @admin.display(description="Résultat")
    def vote_result(self, obj: Election):
        return render_to_string("cla_ca/admin/vote_result.html", {"election": obj})

    @admin.display(description="Participation")
    def vote_participation_stats(self, obj: Election):
        return render_to_string("cla_ca/admin/vote_participation_stats.html", {"election": obj})
