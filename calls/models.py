import uuid

from django.db import models


class Call(models.Model):
    class Voice(models.TextChoices):
        FEMALE = "female", "Female"
        MALE = "male", "Male"

    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        INITIATED = "initiated", "Dialling"
        RINGING = "ringing", "Ringing"
        IN_PROGRESS = "in-progress", "Speaking"
        COMPLETED = "completed", "Completed"
        BUSY = "busy", "Line busy"
        NO_ANSWER = "no-answer", "No answer"
        FAILED = "failed", "Failed"
        CANCELED = "canceled", "Cancelled"
        # We asked the provider to call but never heard whether it accepted.
        UNKNOWN = "unknown", "Unconfirmed"

    # Provider events can arrive late or out of order; status only moves up.
    STATUS_RANK = {
        Status.QUEUED: 0,
        Status.UNKNOWN: 1,
        Status.INITIATED: 2,
        Status.RINGING: 3,
        Status.IN_PROGRESS: 4,
        Status.COMPLETED: 5,
        Status.BUSY: 5,
        Status.NO_ANSWER: 5,
        Status.FAILED: 5,
        Status.CANCELED: 5,
    }
    FINAL_RANK = 5

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # Issued with the form, so submitting the same form twice makes one call.
    submission_id = models.UUIDField(unique=True, editable=False)
    # The browser that placed the call. Only that browser can see it.
    visitor_id = models.UUIDField(editable=False)
    # A keyed hash of the visitor's address, for the hourly limit.
    address_hash = models.CharField(max_length=64, editable=False)
    phone_number = models.CharField(max_length=16)
    voice = models.CharField(max_length=6, choices=Voice)
    sender_name = models.CharField(max_length=60)
    message = models.TextField()

    # Stored per call, so old simulated calls stay labelled after going live.
    provider = models.CharField(max_length=20)
    simulated = models.BooleanField()
    provider_call_id = models.CharField(max_length=64, blank=True)
    status = models.CharField(max_length=12, choices=Status, default=Status.QUEUED)
    error = models.CharField(max_length=300, blank=True)
    duration_seconds = models.PositiveIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["visitor_id", "-created_at"]),
            models.Index(fields=["address_hash", "-created_at"]),
            models.Index(fields=["phone_number", "-created_at"]),
        ]

    def __str__(self):
        return f"{self.phone_number} ({self.get_status_display()})"

    @property
    def is_final(self):
        return self.STATUS_RANK[self.status] == self.FINAL_RANK
