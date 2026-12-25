from decimal import Decimal

from django import forms
from django.contrib.auth import get_user_model

from apps.wallet.forms import UsdtAssetField


class TaskForm(forms.Form):
    worker_key = forms.CharField(label="Worker transfer key", max_length=35)
    title = forms.CharField(max_length=160)
    deadline = forms.DateTimeField(widget=forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"), input_formats=["%Y-%m-%dT%H:%M"])
    budget = forms.DecimalField(label="Budget (USDT)", min_value=Decimal("0.00"), max_digits=14, decimal_places=2)
    currency = UsdtAssetField()
    allowed_tools = forms.CharField(help_text="Comma-separated tool names, for example catalog.search")
    allowed_actions = forms.CharField(help_text="Comma-separated actions, for example purchase")
    acceptance_criteria = forms.CharField(widget=forms.Textarea(attrs={"rows": 4}), help_text="One required criterion per line.")

    def clean_worker_key(self):
        transfer_key = self.cleaned_data["worker_key"].strip().upper()
        try:
            self.worker = get_user_model().objects.get(
                profile__transfer_key=transfer_key,
                is_active=True,
                is_verified=True,
            )
        except get_user_model().DoesNotExist as exc:
            raise forms.ValidationError("No verified active account matches that transfer key.") from exc
        return transfer_key

    def clean_acceptance_criteria(self):
        criteria = [line.strip() for line in self.cleaned_data["acceptance_criteria"].splitlines() if line.strip()]
        if not criteria:
            raise forms.ValidationError("Add at least one acceptance criterion.")
        self.criteria = criteria
        return self.cleaned_data["acceptance_criteria"]


class ArtifactForm(forms.Form):
    text = forms.CharField(required=False, max_length=20_000, widget=forms.Textarea(attrs={"rows": 8}))
    file = forms.FileField(required=False, help_text="Optional TXT, PDF, JSON, CSV, or Markdown file up to 5 MB.")

    def clean_file(self):
        upload = self.cleaned_data.get("file")
        if not upload:
            return upload
        if upload.size > 5 * 1024 * 1024:
            raise forms.ValidationError("File must be 5 MB or smaller.")
        if not upload.name.lower().endswith((".txt", ".pdf", ".json", ".csv", ".md")):
            raise forms.ValidationError("Unsupported file type.")
        allowed_types = {
            ".pdf": {"application/pdf"},
            ".json": {"application/json", "text/plain"},
            ".csv": {"text/csv", "application/csv", "text/plain"},
            ".txt": {"text/plain"},
            ".md": {"text/markdown", "text/plain"},
        }
        extension = "." + upload.name.rsplit(".", 1)[-1].lower()
        if upload.content_type not in allowed_types[extension]:
            raise forms.ValidationError("File content type does not match its extension.")
        header = upload.read(8)
        upload.seek(0)
        if extension == ".pdf" and not header.startswith(b"%PDF-"):
            raise forms.ValidationError("The uploaded PDF has an invalid signature.")
        if extension != ".pdf" and b"\x00" in header:
            raise forms.ValidationError("Text-based uploads cannot contain binary data.")
        return upload

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get("text") and not cleaned.get("file"):
            raise forms.ValidationError("Submit text or an approved file.")
        return cleaned


class VerificationForm(forms.Form):
    verdict = forms.ChoiceField(choices=(("PASS", "Pass"), ("FAIL", "Fail"), ("INCONCLUSIVE", "Inconclusive")))
    notes = forms.CharField(max_length=1000, widget=forms.Textarea(attrs={"rows": 4}))


class FundingForm(forms.Form):
    amount = forms.DecimalField(label="Amount (USDT)", min_value=Decimal("0.01"), max_digits=14, decimal_places=2)


class StepUpPasswordForm(forms.Form):
    """Web step-up for task funding and release, matching transfers and the mobile API."""

    password = forms.CharField(widget=forms.PasswordInput, help_text="Confirm with your current password.")


class DisputeForm(forms.Form):
    reason = forms.CharField(max_length=240, widget=forms.Textarea(attrs={"rows": 4}))
