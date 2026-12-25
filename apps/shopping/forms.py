from django import forms

from apps.wallet.models import PriceCurrency


class CatalogSearchForm(forms.Form):
    query = forms.CharField(required=False, max_length=120)
    currency = forms.ChoiceField(required=False, choices=(("", "All currencies"), *PriceCurrency.choices))


class QuantityForm(forms.Form):
    quantity = forms.IntegerField(min_value=1, max_value=100, initial=1)
