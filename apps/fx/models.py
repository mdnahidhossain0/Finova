from django.db import models


class ExchangeRate(models.Model):
    """Units of `currency` per 1 USD, from the configured FX provider. Display estimates only."""

    currency = models.CharField(max_length=3, primary_key=True)
    per_usd = models.DecimalField(max_digits=24, decimal_places=10)
    provider_updated_at = models.DateTimeField()
    fetched_at = models.DateTimeField()

    class Meta:
        ordering = ("currency",)
        constraints = [models.CheckConstraint(condition=models.Q(per_usd__gt=0), name="fx_rate_positive")]

    def __str__(self):
        return f"1 USD = {self.per_usd} {self.currency}"
