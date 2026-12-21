from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction
from django.db.models import Q
from django.db.models.signals import post_delete
from django.urls import reverse
from django.dispatch import receiver

from skillhub.storage_backends import private_delivery_storage, public_media_storage


def delivery_upload_to(instance, filename):
    extension = Path(filename).suffix.lower()
    return f"deliveries/{instance.pk}/{uuid4().hex}{extension}"


def normalize_phone_number(phone):
    return "".join(character for character in phone if character.isdigit())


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
    image = models.FileField(
        upload_to="services/%Y/%m/",
        storage=public_media_storage,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("created_at", "pk")


@receiver(post_delete, sender=ServiceImage)
def delete_service_image_file(sender, instance, **kwargs):
    if instance.image:
        image = instance.image
        transaction.on_commit(lambda: image.delete(save=False))


class ProviderContact(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="provider_contact",
    )
    phone = models.CharField(max_length=32, blank=True)
    phone_normalized = models.CharField(max_length=32, blank=True, editable=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("phone_normalized",),
                condition=~Q(phone_normalized=""),
                name="unique_provider_contact_phone",
            ),
        ]

    def save(self, *args, **kwargs):
        self.phone_normalized = normalize_phone_number(self.phone)
        super().save(*args, **kwargs)


class Booking(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        IN_PROGRESS = "in_progress", "In progress"
        DELIVERED = "delivered", "Delivered"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"
        DECLINED = "declined", "Declined"

    ACTIVE_STATUSES = (
        Status.PENDING,
        Status.IN_PROGRESS,
        Status.DELIVERED,
    )
    ACCEPTED_STATUSES = (
        Status.IN_PROGRESS,
        Status.DELIVERED,
        Status.COMPLETED,
    )

    service = models.ForeignKey(
        "dashboard.Service",
        on_delete=models.CASCADE,
        related_name="bookings",
    )
    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="bookings",
    )
    brief = models.TextField()
    preferred_date = models.DateField(null=True, blank=True)
    quoted_amount = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    delivery_file = models.FileField(
        upload_to=delivery_upload_to,
        storage=private_delivery_storage,
        blank=True,
    )
    delivery_link = models.URLField(max_length=500, blank=True)
    delivery_note = models.TextField(max_length=1000, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=("buyer", "status")),
            models.Index(fields=("service", "status")),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=("service", "buyer"),
                condition=Q(status__in=("pending", "in_progress", "delivered")),
                name="unique_active_booking_per_buyer_service",
            ),
        ]


    def save(self, *args, **kwargs):
        if self._state.adding and self.quoted_amount is None:
            try:
                service = self.service
            except Service.DoesNotExist:
                service = None
            if service is not None:
                self.quoted_amount = service.amount
        super().save(*args, **kwargs)


    def __str__(self) -> str:
        try:
            status_label = self.Status(self.status).label
        except ValueError:
            status_label = self.status
        return f"Booking #{self.pk} - {self.service} ({status_label})"


@receiver(post_delete, sender=Booking)
def delete_booking_delivery_file(sender, instance, **kwargs):
    if instance.delivery_file:
        delivery_file = instance.delivery_file
        transaction.on_commit(lambda: delivery_file.delete(save=False))


class ChatMessage(models.Model):
    booking = models.ForeignKey(
        Booking,
        on_delete=models.CASCADE,
        related_name="chat_messages",
    )
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="booking_chat_messages",
    )
    text = models.CharField(max_length=2000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("created_at", "pk")

    def __str__(self):
        return f"Message for booking #{self.booking_id} by {self.sender}"


class Notification(models.Model):
    class Kind(models.TextChoices):
        BOOKING_REQUEST = "booking_request", "Booking request"
        CHAT_MESSAGE = "chat_message", "Chat message"
        PROJECT_DELIVERY = "project_delivery", "Project delivery"
        REVIEW_RECEIVED = "review_received", "Review received"

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="skillhub_notifications",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sent_skillhub_notifications",
    )
    booking = models.ForeignKey(
        Booking,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    kind = models.CharField(max_length=20, choices=Kind.choices)
    message = models.CharField(max_length=255)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "-pk")
        indexes = [
            models.Index(fields=("recipient", "is_read", "created_at")),
        ]

    @property
    def target_url(self):
        if self.kind == self.Kind.CHAT_MESSAGE:
            return reverse("booking_chat", args=(self.booking_id,))
        if self.kind == self.Kind.PROJECT_DELIVERY:
            return f"{reverse('client')}#orders"
        return f"{reverse('dashboard')}#orders"

    def __str__(self):
        return f"Notification for {self.recipient} ({self.kind})"


class Review(models.Model):
    RATING_CHOICES = tuple((rating, f"{rating} out of 5") for rating in range(1, 6))

    booking = models.OneToOneField(
        Booking,
        on_delete=models.CASCADE,
        related_name="review",
    )
    rating = models.PositiveSmallIntegerField(
        choices=RATING_CHOICES,
        validators=(MinValueValidator(1), MaxValueValidator(5)),
    )
    comment = models.TextField(max_length=1000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "-pk")
        constraints = [
            models.CheckConstraint(
                condition=Q(rating__gte=1, rating__lte=5),
                name="review_rating_between_1_and_5",
            ),
        ]

    def __str__(self):
        return f"Review for booking #{self.booking_id}: {self.rating}/5"


class ServiceReport(models.Model):
    class Reason(models.TextChoices):
        SUSPECTED_FRAUD = "suspected-fraud", "Suspected fraud or scam"
        MISLEADING_LISTING = "misleading-listing", "Misleading service description"
        PROHIBITED_CONTENT = "prohibited-content", "Inappropriate or prohibited content"
        OTHER = "other", "Other concern"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending review"
        REVIEWED = "reviewed", "Reviewed"
        ACTION_TAKEN = "action_taken", "Action taken"
        DISMISSED = "dismissed", "Dismissed"

    service = models.ForeignKey(
        Service,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reports",
    )
    service_title = models.CharField(max_length=70)
    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="service_reports",
    )
    reason = models.CharField(max_length=32, choices=Reason.choices)
    details = models.TextField(max_length=500, blank=True)
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    admin_notes = models.TextField(max_length=1000, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_service_reports",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at", "-pk")

    def __str__(self):
        return f"Report #{self.pk}: {self.service_title}"