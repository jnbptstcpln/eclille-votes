from django.contrib import admin
from django.template.loader import render_to_string
from django.utils.timezone import localtime

from cla_votes.utils import admin_link

from .models import Candidate, Election, VoteProxy


@admin.register(Election)
class CampaignAdmin(admin.ModelAdmin):
    class CandidateInline(admin.StackedInline):
        fields = ["first_name", "last_name", "photo"]
        model = Candidate
        extra = 0
        classes = ["collapse"]

    class ProxiesInline(admin.StackedInline):
        autocomplete_fields = ["user"]
        fields = ["user", "names", "total", "voted_on"]
        readonly_fields = ["total", "voted_on"]
        model = VoteProxy
        extra = 0
        classes = ["collapse"]

        @admin.display(description="Nombre de voix")
        def total(self, obj: VoteProxy):
            return obj.total

    fields = (
        "name",
        ("starts_on", "ends_on"),
        "is_active",
        "publish_ballots",
        "vote_link",
        "ballots_link",
        "vote_result",
        "vote_votes",
    )
    readonly_fields = ["vote_link", "ballots_link", "vote_result", "vote_votes", "election_school_year"]
    list_display = ("election_label", "election_school_year", "election_start")
    ordering = ("-starts_on",)
    inlines = [CandidateInline, ProxiesInline]

    @admin.display(description="Vote")
    def election_label(self, obj: Election):
        return obj.name

    @admin.display(description="Année scolaire")
    def election_school_year(self, obj: Election):
        return f"{obj.school_year}/{obj.school_year + 1}"

    @admin.display(description="Début")
    def election_start(self, obj: Election):
        return f"{localtime(obj.starts_on):%d/%m/%Y}"

    @admin.display(description="Lien vers la page de vote")
    def vote_link(self, obj: Election):
        if obj.pk:
            return admin_link("cla_customvotes:vote", obj.uuid)
        else:
            return ""

    @admin.display(description="Lien vers les bulletins publics")
    def ballots_link(self, obj: Election):
        if not obj.pk:
            return ""
        return admin_link("cla_public:ballots", obj.ballot_key)

    @admin.display(description="Résultat")
    def vote_result(self, obj: Election):
        return render_to_string("cla_customvotes/admin/vote_result.html", {"election": obj})

    @admin.display(description="Votants")
    def vote_votes(self, obj: Election):
        return render_to_string("cla_customvotes/admin/votes.html", {"election": obj})
