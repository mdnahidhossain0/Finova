from django import forms

from apps.ai_gateway.models import AIProviderConfig


class ProviderForm(forms.Form):
    name = forms.CharField(max_length=80)
    provider = forms.ChoiceField(choices=AIProviderConfig.Provider.choices)
    model_name = forms.CharField(max_length=120)
    base_url = forms.URLField(required=False, assume_scheme="https")
    credential = forms.CharField(
        label="API key",
        widget=forms.PasswordInput,
        help_text="Write-only; existing API keys are never displayed.",
    )
    enabled = forms.BooleanField(required=False)


class ResolutionForm(forms.Form):
    outcome = forms.ChoiceField(choices=(("RELEASED", "Full release"), ("REFUNDED", "Full refund")))
    reason = forms.CharField(max_length=240, widget=forms.Textarea(attrs={"rows": 4}))
