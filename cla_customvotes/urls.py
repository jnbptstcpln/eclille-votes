from django.urls import path

from .views import ElectionVoteProxyView, ElectionVoteView

app_name = "cla_customvotes"
urlpatterns = [
    path("votes/<uuid:vote_uuid>", ElectionVoteView.as_view(), name="vote"),
    path("votes/<uuid:vote_uuid>/procurations", ElectionVoteProxyView.as_view(), name="vote_proxy"),
]
