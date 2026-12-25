from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.core.mail import send_mail
from django.core.exceptions import ImproperlyConfigured
from django.db import transaction
from django.db import IntegrityError
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from django.views.decorators.http import require_POST, require_http_methods
import logging
import smtplib


from .forms import DeleteAccountForm, IdentityVerificationForm, ProfileForm, RegistrationForm
from .models import IdentityVerification, Profile, User
from .services import deactivate_account, locked_verification, submit_identity_verification
from .tokens import email_verification_token

logger = logging.getLogger(__name__)


def _send_verification(request, user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = email_verification_token.make_token(user)
    path = reverse("accounts:verify", kwargs={"uidb64": uid, "token": token})
    url = request.build_absolute_uri(path)
    send_mail(
        "Verify your Finova email",
        f"Verify your email using this link:\n{url}",
        None,
        [user.email],
    )


@require_http_methods(["GET", "POST"])
def register(request):
    if request.user.is_authenticated:
        return redirect("home")
    form = RegistrationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                user = form.save()
        except IntegrityError:
            form.add_error("email", "An account with this email already exists.")
            return render(request, "accounts/register.html", {"form": form})
        login(request, user)
        try:
            _send_verification(request, user)
        except (OSError, smtplib.SMTPException):
            logger.error("Registration verification email could not be delivered")
            messages.warning(request, "Account created. Email delivery is delayed; you can request another verification email.")
        else:
            messages.success(request, "Account created. Check your email for the verification link.")
        return redirect("home")
    return render(request, "accounts/register.html", {"form": form})


@login_required
@require_POST
def send_verification(request):
    if not request.user.is_verified:
        try:
            _send_verification(request, request.user)
        except (OSError, smtplib.SMTPException):
            messages.error(request, "We couldn't send the verification email. Please try again shortly.")
        else:
            messages.success(request, "Verification email sent. Check your inbox.")
    return redirect("home")


def verify(request, uidb64, token):
    try:
        user = User.objects.get(pk=force_str(urlsafe_base64_decode(uidb64)), is_active=True)
    except (TypeError, ValueError, OverflowError, User.DoesNotExist):
        user = None
    if user and email_verification_token.check_token(user, token):
        user.is_verified = True
        user.save(update_fields=["is_verified"])
        messages.success(request, "Email verified.")
    else:
        messages.error(request, "The verification link is invalid or expired.")
    return redirect("home")


@login_required
def settings(request):
    profile, _ = Profile.objects.get_or_create(user=request.user)
    form = ProfileForm(request.POST or None, instance=profile)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Profile settings saved.")
        return redirect("accounts:settings")
    return render(request, "accounts/settings.html", {"form": form})


@login_required
def profile(request):
    profile, _ = Profile.objects.get_or_create(user=request.user)
    verification = IdentityVerification.objects.filter(user=request.user).first()
    return render(request, "accounts/profile.html", {"profile": profile, "verification": verification})


@login_required
@transaction.atomic
def kyc(request):
    verification = locked_verification(request.user) if request.method == "POST" else (
        IdentityVerification.objects.filter(user=request.user).first()
    )
    if verification and verification.status in (IdentityVerification.Status.PENDING, IdentityVerification.Status.APPROVED):
        return render(request, "accounts/kyc.html", {"verification": verification, "form": None})
    initial = {}
    if verification:
        initial = {
            "legal_name": verification.legal_name,
            "date_of_birth": verification.date_of_birth,
            "country_code": verification.country_code,
            "document_type": verification.document_type,
        }
    form = IdentityVerificationForm(request.POST or None, request.FILES or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        try:
            submit_identity_verification(
                user=request.user, cleaned_data=form.cleaned_data, media_files=form.media_files, media_types=form.media_types,
            )
        except ImproperlyConfigured:
            form.add_error(None, "Identity verification is temporarily unavailable. Please try again later.")
            return render(request, "accounts/kyc.html", {"verification": verification, "form": form}, status=503)
        messages.success(request, "Identity verification submitted for administrator review.")
        return redirect("accounts:profile")
    return render(request, "accounts/kyc.html", {"verification": verification, "form": form})


@login_required
@transaction.atomic
def delete_account(request):
    form = DeleteAccountForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if not request.user.check_password(form.cleaned_data["password"]):
            form.add_error("password", "Password is incorrect.")
        else:
            deactivate_account(user=request.user)
            logout(request)
            messages.success(request, "Account access and optional profile data were removed.")
            return redirect("home")
    return render(request, "accounts/delete.html", {"form": form})

