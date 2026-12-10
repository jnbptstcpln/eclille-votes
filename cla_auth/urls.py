from django.urls import path

from .views import CallbackAuthView, LoginAuthView, LogoutAuthView

app_name = "cla_auth"
urlpatterns = [
    path("connexion", LoginAuthView.as_view(), name="login"),
    path("callback", CallbackAuthView.as_view(), name="callback"),
    path("deconnexion", LogoutAuthView.as_view(), name="logout"),
]
