from django.urls import path

from .views import BallotBoardView, IndexPublicView

app_name = "cla_public"
urlpatterns = [
    path("", IndexPublicView.as_view(), name="index"),
    path("bulletins/<str:key>", BallotBoardView.as_view(), name="ballots"),
]
