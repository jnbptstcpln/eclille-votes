import time
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from django.contrib.auth.models import User
from django.test import TestCase
from joserfc import jwt
from joserfc.jwk import RSAKey

from .models import UserInfos
from .views import cla

KEY = RSAKey.generate_key(2048, parameters={"kid": "test"})
ISSUER = "https://cla.example/auth"
METADATA = {
    "issuer": ISSUER,
    "authorization_endpoint": f"{ISSUER}/authorize/",
    "token_endpoint": f"{ISSUER}/token/",
    "end_session_endpoint": f"{ISSUER}/logout/",
    "id_token_signing_alg_values_supported": ["RS256"],
    "jwks": {"keys": [KEY.as_dict(private=False)]},
}


@patch.object(cla, "load_server_metadata", return_value=METADATA)
class OidcLoginTest(TestCase):
    def start_login(self, next_url="/bdx"):
        response = self.client.get(f"/auth/connexion?next={next_url}")
        query = {k: v[0] for k, v in parse_qs(urlparse(response["Location"]).query).items()}
        return response, query

    def finish_login(self, query, key=KEY, **claims):
        now = int(time.time())
        id_token_claims = {
            "iss": ISSUER, "aud": cla.client_id, "sub": "jean.dupont", "nonce": query["nonce"],
            "iat": now, "exp": now + 300, "given_name": "Jean", "family_name": "Dupont",
            "email": "jean.dupont@centrale.centralelille.fr", "promo": 2029, "cursus": "G1",
        } | claims  # fmt: skip
        id_token = jwt.encode({"alg": "RS256", "kid": "test"}, id_token_claims, key)
        token = {"access_token": "at", "token_type": "Bearer", "id_token": id_token}
        with patch.object(cla, "fetch_access_token", return_value=token) as fetch:
            response = self.client.get(f"/auth/callback?code=abc&state={query['state']}")
        return response, fetch

    def test_login_uses_pkce_and_requests_cla_claims(self, _):
        response, query = self.start_login()
        self.assertTrue(response["Location"].startswith(METADATA["authorization_endpoint"]))
        self.assertEqual(query["code_challenge_method"], "S256")
        self.assertIn("code_challenge", query)
        self.assertEqual(query["scope"], "openid profile email cla")
        self.assertEqual(query["redirect_uri"], "http://testserver/auth/callback")

    def test_callback_logs_in_and_matches_existing_user(self, _):
        existing = User.objects.create(username="jean.dupont")
        UserInfos.objects.create(user=existing, promo=2028, cursus="G2")
        _, query = self.start_login()
        response, fetch = self.finish_login(query)

        self.assertRedirects(response, "/bdx", fetch_redirect_response=False)
        self.assertIn("code_verifier", fetch.call_args.kwargs)  # PKCE verifier sent with the code
        user = User.objects.get()
        self.assertEqual((user.pk, user.email), (existing.pk, "jean.dupont@centrale.centralelille.fr"))
        self.assertEqual(UserInfos.objects.get(user=user).promo, 2029)
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)
        page = self.client.get("/")
        self.assertContains(page, "Connecté en tant que")
        self.assertContains(page, '<span class="session-name">Jean Dupont</span>')
        college = UserInfos.objects.get(user=user).college.upper()
        self.assertContains(page, f'<span class="session-college">{college}</span>')

    def test_forged_id_token_is_rejected(self, _):
        _, query = self.start_login()
        response, _ = self.finish_login(query, key=RSAKey.generate_key(2048, parameters={"kid": "test"}))
        self.assertTemplateUsed(response, "cla_auth/error.html")
        self.assertFalse(User.objects.exists())

    def test_replayed_nonce_is_rejected(self, _):
        _, query = self.start_login()
        response, _ = self.finish_login(query, nonce="another")
        self.assertTemplateUsed(response, "cla_auth/error.html")

    def test_unknown_state_is_rejected(self, _):
        self.start_login()
        response, _ = self.finish_login({"state": "forged", "nonce": "x"})
        self.assertTemplateUsed(response, "cla_auth/error.html")

    def test_next_cannot_redirect_to_another_site(self, _):
        self.client.force_login(User.objects.create(username="alice"))
        response = self.client.get("/auth/connexion?next=https://evil.example/")
        self.assertRedirects(response, "/", fetch_redirect_response=False)

    def test_logout_also_ends_cla_session(self, _):
        _, query = self.start_login()
        self.finish_login(query)
        response = self.client.get("/auth/deconnexion")
        location = urlparse(response["Location"])
        self.assertEqual(f"{location.scheme}://{location.netloc}{location.path}", METADATA["end_session_endpoint"])
        # No id_token_hint: CLA asks for confirmation before ending its own session
        self.assertEqual(
            parse_qs(location.query), {"client_id": [cla.client_id], "post_logout_redirect_uri": ["http://testserver/"]}
        )
        self.assertNotIn("_auth_user_id", self.client.session)
