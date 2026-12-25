from decimal import Decimal

from django import forms
from django.contrib.auth import get_user_model

from apps.wallet.forms import UsdtAssetField


class MoneyRequestForm(forms.Form):
    payer_key = forms.CharField(label="Payer transfer key", max_length=35)
    amount = forms.DecimalField(label="Amount (USDT)", min_value=Decimal("0.01"), max_digits=14, decimal_places=2)
    currency = UsdtAssetField()
    note = forms.CharField(max_length=240, required=False, widget=forms.Textarea(attrs={"rows": 3}))

    def clean_payer_key(self):
        transfer_key = self.cleaned_data["payer_key"].strip().upper()
        try:
            self.payer = get_user_model().objects.get(profile__transfer_key=transfer_key, is_active=True)
        except get_user_model().DoesNotExist as exc:
            raise forms.ValidationError("No active account matches that transfer key.") from exc
        return transfer_key

    @property
    def amount_minor(self):
        return int(self.cleaned_data["amount"] * 100)
