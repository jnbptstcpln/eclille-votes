import logging

from django.contrib import messages
from django.shortcuts import redirect, render


def error_400(request, exception=None):
    return render(request, "error/error-400.html", status=400)


def error_403(request, exception=None):
    return render(request, "error/error-403.html", status=403)


def error_404(request, exception=None):
    return render(request, "error/error-404.html", status=404)


def error_500(request):

    return render(
        request,
        "error/error-500.html",
        status=500,
    )


def csrf_failure(request, reason=""):
    # A vote page left open (session over, or a re-login in another tab that renewed the token)
    # posts a stale token: instead of a dead-end 403, send the user back to a fresh form.
    # Nothing was saved, and the redirect is a GET, so no loop.
    # Names only, never values: tells a dropped cookie apart from a stale token
    logging.getLogger("django.security.csrf").warning("CSRF failure, cookies sent: %s", sorted(request.COOKIES))
    messages.warning(request, "La page avait expiré : ton vote n'a pas été pris en compte, recommence.")
    return redirect(request.get_full_path())
