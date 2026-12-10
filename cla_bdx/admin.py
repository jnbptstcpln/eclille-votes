from django.contrib import admin
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.timezone import localtime

from cla_votes.utils import admin_link

from .models import Campaign, CampaignRegulation, List, Vote


@admin.register(Campaign)
class CampaignAdmin(admin.ModelAdmin):
    class ListInline(admin.TabularInline):
        fields = ["name", "logo", "program", "penality"]
        model = List

    class VoteInline(admin.TabularInline):
        fields = ["starts_on", "ends_on", "status", "voters", "display_result_on"]
        readonly_fields = ["status", "voters"]
        model = Vote
        extra = 0

        @admin.display(description="Votants")
        def voters(self, obj: Vote):
            return obj.votes.count()

        @admin.display(description="Statut")
        def status(self, obj: Vote):
            if obj.starts_on is None or obj.ends_on is None:
                return "Mal défini"
            elif obj.starts_on > timezone.now():
                return "Planifié"
            elif obj.ends_on <= timezone.now():
                return "Terminé"
            else:
                return "En cours"

    fields = (
        "campaign_school_year",
        "type",
        ("starts_on", "ends_on"),
        "vote_link",
        "vote_result",
        "vote_participation_stats",
        "vote_penalities",
    )
    readonly_fields = [
        "vote_link",
        "vote_result",
        "vote_participation_stats",
        "vote_penalities",
        "campaign_school_year",
    ]
    list_display = ("campaign_label", "campaign_start", "campaign_end", "campaign_vote")
    ordering = ("-starts_on",)
    inlines = [
        ListInline,
        VoteInline,
    ]

    @admin.display(description="Campagne")
    def campaign_label(self, obj: Campaign):
        return f"{obj.school_year}/{obj.school_year + 1} - {obj.get_type_display()}"

    @admin.display(description="Année scolaire")
    def campaign_school_year(self, obj: Campaign):
        return f"{obj.school_year}/{obj.school_year + 1}"

    @admin.display(description="Début")
    def campaign_start(self, obj: Campaign):
        return f"{localtime(obj.starts_on):%d/%m/%Y}"

    @admin.display(description="Fin")
    def campaign_end(self, obj: Campaign):
        return f"{localtime(obj.ends_on):%d/%m/%Y}"

    @admin.display(description="Vote")
    def campaign_vote(self, obj: Campaign):
        if not hasattr(obj, "vote"):
            return "Aucun vote planifié"
        starts_on, ends_on = localtime(obj.vote.starts_on), localtime(obj.vote.ends_on)
        return f"{starts_on:%d/%m/%Y} : {starts_on:%Hh%M} - {ends_on:%Hh%M}"

    @admin.display(description="Lien vers la page de vote")
    def vote_link(self, obj: Campaign):
        if hasattr(obj, "vote"):
            return admin_link("cla_bdx:vote", type=obj.type)
        return "Aucun vote planifié"

    @admin.display(description="Pénalités")
    def vote_penalities(self, obj: Campaign):
        return render_to_string("cla_bdx/admin/vote_penality.html", {"campaign": obj})

    @admin.display(description="Résultat")
    def vote_result(self, obj: Campaign):
        return render_to_string("cla_bdx/admin/vote_result.html", {"campaign": obj})

    @admin.display(description="Participation")
    def vote_participation_stats(self, obj: Campaign):
        return render_to_string("cla_bdx/admin/vote_participation_stats.html", {"campaign": obj})


@admin.register(CampaignRegulation)
class CampaignRegulationAdmin(admin.ModelAdmin):
    ordering = ("-voted_on",)
