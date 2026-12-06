"""Login with CLA's OpenID Connect provider (authorization code flow + PKCE)."""

from urllib.parse import urlencode

import requests
from authlib.integrations.base_client import OAuthError
from authlib.integrations.django_client import OAuth
from django.conf import settings
from django.contrib.auth import login, logout
from django.contrib.auth.models import User
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.generic import View
from joserfc.errors import JoseError

from .models import UserInfos

oauth = OAuth()
oauth.register(
    name="cla",
    server_metadata_url=f"{settings.CLA_ISSUER}/.well-known/openid-configuration",
    client_id=settings.CLA_CLIENT_ID,
    client_secret=settings.CLA_CLIENT_SECRET,
    client_kwargs={"scope": "openid profile email cla", "code_challenge_method": "S256"},
)
cla = oauth.create_client("cla")


def redirect_next(req):
    # Only follow `next` to this site, never to an attacker's (open redirect)
    next_url = req.session.get("next")
    if not url_has_allowed_host_and_scheme(next_url, allowed_hosts={req.get_host()}, require_https=req.is_secure()):
        next_url = reverse("cla_public:index")
    return redirect(next_url)


class LoginAuthView(View):
    def get(self, req):
        req.session["next"] = req.GET.get("next")
        if req.user.is_authenticated:
            return redirect_next(req)
        try:
            # Stores state, nonce and the PKCE code verifier in the session
            return cla.authorize_redirect(req, req.build_absolute_uri(reverse("cla_auth:callback")))
        except requests.RequestException:
            return render(req, "cla_auth/error.html")


class CallbackAuthView(View):
    def get(self, req):
        try:
            # Checks state, sends the code verifier, verifies the ID token (signature, issuer, audience, nonce)
            token = cla.authorize_access_token(req)
        except OAuthError, JoseError, requests.RequestException:
            return render(req, "cla_auth/error.html")

        claims = token.get("userinfo")  # Verified ID token claims
        if not claims:
            return render(req, "cla_auth/error.html")
        # `sub` is the username of the old CLA SSO: existing accounts are found again
        user, _ = User.objects.update_or_create(
            username=claims["sub"],
            defaults={
                "first_name": claims.get("given_name", ""),
                "last_name": claims.get("family_name", ""),
                "email": claims.get("email", ""),
            },
        )
        UserInfos.objects.update_or_create(
            user=user, defaults={"promo": claims.get("promo") or 0, "cursus": claims.get("cursus") or ""}
        )

        login(req, user)
        return redirect_next(req)


class LogoutAuthView(View):
    def get(self, req):
        logout(req)  # Flushes the whole local session
        # Then CLA's logout, without id_token_hint: CLA asks the user to confirm before ending
        # its own session too, so the next person on a shared computer is not logged in as us.
        # client_id lets CLA check the return URL against the application's "Post logout redirect uris".
        query = urlencode({"client_id": cla.client_id, "post_logout_redirect_uri": req.build_absolute_uri("/")})
        try:
            return redirect(f"{cla.load_server_metadata()['end_session_endpoint']}?{query}")
        except requests.RequestException, KeyError:  # Provider unreachable / no end_session_endpoint
            return redirect("cla_public:index")
