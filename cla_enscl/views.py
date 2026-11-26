import random
import string

from django.core.mail import send_mail
from django.http.response import Http404
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.generic import View

from .forms import EnsclCodeForm, EnsclLoginForm, EnsclVoteForm
from .models import Election, User, UserVote


class AbstractEnsclView(View):
    def context(self, context):
        context["active_navigation"] = context.get("active_navigation", "enscl")
        return context


class EnsclLoginView(AbstractEnsclView):
    def get(self, req):
        login_form = EnsclLoginForm()
        return render(req, "cla_enscl/login/login.html", self.context({"form": login_form}))

    def post(self, req):
        login_form = EnsclLoginForm(req.POST)

        if login_form.is_valid():
            user = User.objects.filter(email=login_form.cleaned_data["email"]).first()

            if user is not None:
                user.code = "-".join(
                    ["".join(random.choice(string.ascii_lowercase + string.digits) for j in range(4)) for i in range(2)]
                ).upper()
                send_mail(
                    "Code d'accès au vote",
                    f"Voici le code pour accéder au vote : {user.code}",
                    "cla@centralelille.fr",
                    [user.email],
                    fail_silently=True,
                )
                user.email_sent_on = timezone.now()
                user.save()

                req.session["enscl_email"] = user.email
                return redirect("cla_enscl:code")
            else:
                login_form.add_error("email", "Cette adresse mail ne correspond à aucun compte")

        return render(req, "cla_enscl/login/login.html", self.context({"form": login_form}))


class EnsclCodeView(AbstractEnsclView):
    def get(self, req):

        email = req.session.get("enscl_email")
        user = User.objects.filter(email=email).first() if email else None
        if user is None:
            return redirect("cla_enscl:login")

        code_form = EnsclCodeForm()
        return render(req, "cla_enscl/login/code.html", self.context({"form": code_form, "user": user}))

    def post(self, req):

        email = req.session.get("enscl_email")
        user = User.objects.filter(email=email).first() if email else None
        if user is None:
            return redirect("cla_enscl:login")

        code_form = EnsclCodeForm(req.POST)

        if code_form.is_valid():
            if code_form.cleaned_data["code"] == user.code:
                req.session["enscl_user"] = user.email
                return redirect("cla_enscl:vote")

            else:
                code_form.add_error("code", "Le code que vous avez indiqué est incorrect.")

        return render(req, "cla_enscl/login/code.html", self.context({"form": code_form, "user": user}))


class EnsclVoteView(AbstractEnsclView):
    def get(self, req):

        email = req.session.get("enscl_user")
        user = User.objects.filter(email=email).first() if email else None
        if user is None:
            return redirect("cla_enscl:login")

        election = Election.objects.ongoing()
        if election is None:
            raise Http404()

        if election.did_user_vote(user):
            return self.render_already_vote(election)

        form = EnsclVoteForm()

        return render(req, "cla_enscl/member/vote.html", self.context({"election": election, "form": form}))

    def post(self, req):

        email = req.session.get("enscl_user")
        user = User.objects.filter(email=email).first() if email else None
        if user is None:
            return redirect("cla_enscl:login")

        election = Election.objects.ongoing()
        if election is None:
            raise Http404()

        if election.did_user_vote(user):
            return self.render_already_vote(election)

        form = EnsclVoteForm(req.POST)

        if form.is_valid():
            UserVote.objects.create(user=user, election=election, content=form.cleaned_data)
            return render(req, "cla_enscl/member/did_vote.html", self.context({"election": election}))

        return render(req, "cla_enscl/member/vote.html", self.context({"election": election, "form": form}))

    def render_already_vote(self, election):
        return render(self.request, "cla_enscl/member/already_vote.html", self.context({"election": election}))
