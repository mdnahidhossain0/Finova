import re
from decimal import Decimal, InvalidOperation

from django import forms

from apps.connectors.providers import SPECS

from .models import AgentPreference


class TaskForm(forms.Form):
    text = forms.CharField(
        max_length=2000, label="What should the assistant do?",
        widget=forms.Textarea(attrs={
            "rows": 3, "maxlength": 2000,
            "placeholder": "Find the best laptop under ৳80,000, compare connected stores and add the best option to my cart.",
        }),
    )


def _brand_list(value):
    items = [" ".join(part.split()) for part in re.split(r"[,\n]", value or "")]
    items = [item[:40] for item in items if item]
    if len(items) > 15:
        raise forms.ValidationError("List at most 15 brands.")
    return list(dict.fromkeys(items))


class PreferenceForm(forms.Form):
    priority = forms.ChoiceField(choices=AgentPreference.Priority.choices, label="When comparing, prefer")
    favorite_brands = forms.CharField(required=False, max_length=600, label="Brands you like", help_text="Comma separated.")
    avoided_brands = forms.CharField(required=False, max_length=600, label="Brands to avoid", help_text="Comma separated. The agent never recommends these.")
    preferred_providers = forms.MultipleChoiceField(
        required=False, label="Stores you prefer", widget=forms.CheckboxSelectMultiple,
        choices=[(spec.slug, spec.name) for spec in SPECS if spec.category != "productivity"],
    )
    spend_cap = forms.CharField(
        required=False, max_length=12, label="Spending cap per action (USD)",
        help_text="The agent won't prepare a cart, order or booking above this. Leave empty for no cap.",
    )
    auto_search = forms.BooleanField(required=False, label="Search and compare automatically after planning")
    remember_history = forms.BooleanField(required=False, label="Remember my searches and choices to personalise results")

    def clean_favorite_brands(self):
        return _brand_list(self.cleaned_data["favorite_brands"])

    def clean_avoided_brands(self):
        return _brand_list(self.cleaned_data["avoided_brands"])

    def clean_spend_cap(self):
        value = (self.cleaned_data["spend_cap"] or "").replace(",", "").strip()
        if not value:
            return None
        try:
            amount = Decimal(value)
        except InvalidOperation as exc:
            raise forms.ValidationError("Enter an amount such as 700 or 650.50.") from exc
        if not amount.is_finite() or amount <= 0 or amount > Decimal("1000000") or amount.as_tuple().exponent < -2:
            raise forms.ValidationError("Enter a positive amount with at most 2 decimals.")
        return int(amount * 100)
