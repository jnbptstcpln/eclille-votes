from django.contrib import admin
from django.template.loader import render_to_string

from cla_votes.utils import admin_link

from .models import Election, User

admin.site.register(User)


@admin.register(Election)
class CampaignAdmin(admin.ModelAdmin):
    fields = (("starts_on", "ends_on"), "vote_link", "vote_result")
    readonly_fields = ["vote_link", "vote_result"]

    @admin.display(description="Lien vers la page de vote")
    def vote_link(self, obj: Election):
        return admin_link("cla_enscl:vote")

    @admin.display(description="Résultat")
    def vote_result(self, obj: Election):
        return render_to_string("cla_enscl/admin/vote_result.html", {"election": obj})
