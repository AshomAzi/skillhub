from django import forms

from dashboard.models import Service, ServiceReport


class MarketplaceFilterForm(forms.Form):
    DELIVERY_DAYS = (
        ("all", "Any timeframe"),
        ("1", "Within 1 day"),
        ("3", "Within 3 days"),
        ("5", "Within 5 days"),
        ("7", "Within 1 week"),
        ("14", "Within 2 weeks"),
    )

    q = forms.CharField(required=False, max_length=100)
    category = forms.ChoiceField(
        required=False,
        choices=[("", "All services"), *Service.Category.choices],
    )
    min_price = forms.DecimalField(
        required=False,
        min_value=0,
        max_digits=10,
        decimal_places=2,
    )
    max_price = forms.DecimalField(
        required=False,
        min_value=0,
        max_digits=10,
        decimal_places=2,
    )
    delivery_days = forms.ChoiceField(
        required=False,
        choices=DELIVERY_DAYS,
        initial="all",
    )

    def clean(self):
        cleaned_data = super().clean()
        minimum = cleaned_data.get("min_price")
        maximum = cleaned_data.get("max_price")
        if minimum is not None and maximum is not None and minimum > maximum:
            self.add_error("max_price", "Maximum price must be greater than minimum price.")
        return cleaned_data


class ServiceReportForm(forms.ModelForm):
    class Meta:
        model = ServiceReport
        fields = ("reason", "details")
        widgets = {
            "details": forms.Textarea(
                attrs={
                    "rows": 4,
                    "maxlength": 500,
                    "placeholder": "Share any details that clarify your concern.",
                }
            ),
        }
        labels = {
            "reason": "Why are you reporting this service?",
            "details": "Additional details (optional)",
        }
