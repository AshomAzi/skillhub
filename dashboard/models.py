from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models


class Service(models.Model):
    class Category(models.TextChoices):
        TECH = "tech", "Tech"
        WRITING_RESEARCH = "writing-research", "Writing & Research"
        ACADEMIC_RESEARCH = "academic-research", "Academic & Research"
        BEAUTY_GROOMING = "beauty-grooming", "Beauty & Grooming"
        CREATIVE_MEDIA = "creative-media", "Creative & Media"
        TUTORING = "tutoring", "Tutoring"
        MARKETING = "marketing", "Marketing"
        OTHER = "other", "Other"

    class Billing(models.TextChoices):
        PER_SERVICE = "per service", "Per service"
        PER_HOUR = "per hour", "Per hour"
        PER_PROJECT = "per project", "Per project"

    class Delivery(models.TextChoices):
        ONE_DAY = "1 day", "1 day"
        TWO_TO_THREE_DAYS = "2-3 days", "2–3 days"
        FIVE_DAYS = "5 days", "5 days"
        ONE_WEEK = "1 week", "1 week"
        TWO_WEEKS = "2 weeks", "2 weeks"

    class Visibility(models.TextChoices):
        ACTIVE = "active", "Active"
        PAUSED = "paused", "Paused"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="services",
    )
    title = models.CharField(max_length=70)
    category = models.CharField(max_length=32, choices=Category.choices)
    description = models.CharField(max_length=500)
    amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("1"))],
    )
    billing = models.CharField(
        max_length=16,
        choices=Billing.choices,
        default=Billing.PER_SERVICE,
    )
    delivery = models.CharField(max_length=16, choices=Delivery.choices)
    visibility = models.CharField(
        max_length=8,
        choices=Visibility.choices,
        default=Visibility.ACTIVE,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at", "-pk")

    def __str__(self):
        return self.title


class ServiceImage(models.Model):
    service = models.ForeignKey(
        Service,
        on_delete=models.CASCADE,
        related_name="images",
    )
    image = models.FileField(upload_to="services/%Y/%m/")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("created_at", "pk")
