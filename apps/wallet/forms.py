from decimal import Decimal

from django import forms
from django.contrib.auth import get_user_model

from .models import Currency
from .networks import WALLET_NETWORKS, is_valid_address, matching_network
from .services import USDT_ONLY_MESSAGE


class UsdtAssetField(forms.ChoiceField):
    """Fixed wallet asset. A tampered value is rejected instead of being ignored."""

    widget = forms.HiddenInput

    def __init__(self, **kwargs):
        super().__init__(
            choices=((Currency.USDT.value, Currency.USDT.label),),
            required=False,
            initial=Currency.USDT.value,
            error_messages={"invalid_choice": USDT_ONLY_MESSAGE},
            **kwargs,
        )

    def clean(self, value):
        return super().clean(value) or Currency.USDT.value


class TransferForm(forms.Form):
    recipient_key = forms.CharField(label="Recipient transfer key", max_length=35)
    amount = forms.DecimalField(label="Amount (USDT)", min_value=Decimal("0.01"), max_digits=14, decimal_places=2)
    currency = UsdtAssetField()

    def clean_recipient_key(self):
        transfer_key = self.cleaned_data["recipient_key"].strip().upper()
        try:
            self.recipient = get_user_model().objects.get(profile__transfer_key=transfer_key, is_active=True)
        except get_user_model().DoesNotExist as exc:
            raise forms.ValidationError("No active account matches that transfer key.") from exc
        return transfer_key

    @property
    def amount_minor(self):
        return int(self.cleaned_data["amount"] * 100)


class TransferConfirmationForm(forms.Form):
    password = forms.CharField(widget=forms.PasswordInput, help_text="Confirm with your current password.")


class ExternalTransferForm(forms.Form):
    network = forms.ChoiceField(
        choices=[(network.code, network.name) for network in WALLET_NETWORKS.values()],
        error_messages={
            "required": "Choose TON or Polygon.",
            "invalid_choice": "USDT can only be sent on TON or Polygon.",
        },
    )
    currency = UsdtAssetField()
    destination = forms.CharField(label="Recipient address", max_length=128, strip=True)
    amount = forms.DecimalField(label="Amount (USDT)", min_value=Decimal("0.01"), max_digits=14, decimal_places=2)
    confirm_network = forms.BooleanField(
        label="I confirmed the recipient accepts USDT on the selected network.",
        error_messages={"required": "Confirm the recipient accepts USDT on this network."},
    )

    def clean(self):
        cleaned = super().clean()
        network = cleaned.get("network")
        destination = cleaned.get("destination")
        if network and destination and not is_valid_address(network, destination):
            selected = WALLET_NETWORKS[network].name
            other = matching_network(destination)
            if other:
                message = f"This is a {WALLET_NETWORKS[other].name} address. Select {WALLET_NETWORKS[other].name} or enter a {selected} address."
            else:
                message = f"Enter a valid {selected} address."
            self.add_error("destination", message)
        return cleaned


class AffordabilityForm(forms.Form):
    amount = forms.DecimalField(label="Purchase amount (USDT)", min_value=Decimal("0.01"), max_digits=14, decimal_places=2)
    currency = UsdtAssetField()
    safety_buffer = forms.IntegerField(
        label="Keep as safety buffer",
        min_value=0,
        max_value=90,
        initial=20,
        required=False,
        help_text="Percentage of your available balance to leave untouched.",
    )

    @property
    def amount_minor(self):
        return int(self.cleaned_data["amount"] * 100)
