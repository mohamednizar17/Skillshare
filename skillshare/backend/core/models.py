from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

User = settings.AUTH_USER_MODEL


class Profile(models.Model):
    VISIBILITY = [(value, value) for value in ("area_only", "city_only", "online_only")]
    user = models.OneToOneField(User, models.CASCADE, related_name="profile")
    location = models.CharField(max_length=100, blank=True)  # Legacy profile field, never an address.
    bio = models.TextField(blank=True, max_length=500)
    city = models.CharField(max_length=100, blank=True)
    area_label = models.CharField(max_length=120, blank=True)
    geohash_6 = models.CharField(max_length=12, blank=True)
    radius_km = models.PositiveSmallIntegerField(default=5, validators=[MinValueValidator(1), MaxValueValidator(50)])
    location_visibility = models.CharField(max_length=20, choices=VISIBILITY, default="area_only")
    is_verified = models.BooleanField(default=False)
    is_suspended = models.BooleanField(default=False)
    suspension_reason = models.CharField(max_length=255, blank=True)
    suspended_at = models.DateTimeField(null=True, blank=True)


class Skill(models.Model):
    EXCHANGE_MODES = [(value, value) for value in ("swap", "credits", "free", "mentor")]
    DELIVERY_MODES = [(value, value) for value in ("in_person", "online", "hybrid")]
    owner = models.ForeignKey(User, models.CASCADE, related_name="skills")
    title = models.CharField(max_length=120)
    category = models.CharField(max_length=50, default="other")
    level = models.CharField(max_length=20, choices=[(x, x) for x in ("Beginner", "Intermediate", "Expert")])
    description = models.TextField(max_length=2000)
    exchange_mode = models.CharField(max_length=20, choices=EXCHANGE_MODES, default="swap")
    delivery_mode = models.CharField(max_length=20, choices=DELIVERY_MODES, default="hybrid")
    duration_minutes = models.PositiveSmallIntegerField(default=60, validators=[MinValueValidator(15), MaxValueValidator(240)])
    tags = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True)
    version = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        if self.pk:
            self.version += 1
        super().save(*args, **kwargs)


class ExchangeRequest(models.Model):
    STATUSES = [(x, x) for x in ("pending", "accepted", "rejected", "declined", "cancelled", "scheduled", "completed")]
    sender = models.ForeignKey(User, models.CASCADE, related_name="sent_requests")
    skill = models.ForeignKey(Skill, models.PROTECT, related_name="requests")
    note = models.CharField(max_length=300)
    status = models.CharField(max_length=12, default="pending", choices=STATUSES)
    scheduled_for = models.DateTimeField(null=True, blank=True)
    requester_confirmed = models.BooleanField(default=False)
    provider_confirmed = models.BooleanField(default=False)
    cancel_reason = models.CharField(max_length=255, blank=True)
    credits_agreed = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=["sender", "status"]), models.Index(fields=["skill", "status"])]


class Message(models.Model):
    sender = models.ForeignKey(User, models.CASCADE, related_name="sent")
    receiver = models.ForeignKey(User, models.CASCADE, related_name="received")
    request = models.ForeignKey(ExchangeRequest, models.CASCADE, related_name="messages", null=True, blank=True)
    body = models.TextField(max_length=2000)
    risk_flag = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)
    created = models.DateTimeField(auto_now_add=True)


class CreditLedgerEntry(models.Model):
    ENTRY_TYPES = [(x, x) for x in ("signup_grant", "settlement_debit", "settlement_credit", "staff_adjustment", "reversal")]
    user = models.ForeignKey(User, models.PROTECT, related_name="credit_entries")
    request = models.ForeignKey(ExchangeRequest, models.SET_NULL, null=True, blank=True, related_name="credit_entries")
    entry_type = models.CharField(max_length=30, choices=ENTRY_TYPES)
    amount = models.DecimalField(max_digits=8, decimal_places=2)
    idempotency_key = models.CharField(max_length=120, unique=True)
    note = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class SessionReview(models.Model):
    TAGS = [(x, x) for x in ("punctual", "patient", "well_prepared", "clear_communicator", "great_mentor")]
    request = models.ForeignKey(ExchangeRequest, models.CASCADE, related_name="reviews")
    reviewer = models.ForeignKey(User, models.CASCADE, related_name="given_reviews")
    reviewee = models.ForeignKey(User, models.CASCADE, related_name="received_reviews")
    rating = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    reliability_tag = models.CharField(max_length=40, choices=[("", "None")] + TAGS, blank=True)
    comment = models.TextField(max_length=1000, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["request", "reviewer"], name="one_review_per_request_reviewer")]


class SafetyReport(models.Model):
    REASONS = [(x, x) for x in ("spam", "unsafe_behavior", "harassment", "scam", "other")]
    STATUSES = [(x, x) for x in ("open", "reviewing", "resolved", "dismissed")]
    reporter = models.ForeignKey(User, models.CASCADE, related_name="safety_reports")
    target_type = models.CharField(max_length=30)
    target_id = models.PositiveBigIntegerField()
    reason = models.CharField(max_length=50, choices=REASONS)
    details = models.TextField(max_length=2000, blank=True)
    status = models.CharField(max_length=20, choices=STATUSES, default="open")
    resolution_notes = models.TextField(blank=True)
    resolved_by = models.ForeignKey(User, models.SET_NULL, null=True, blank=True, related_name="resolved_reports")
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)


class AuditEvent(models.Model):
    actor = models.ForeignKey(User, models.SET_NULL, null=True, blank=True, related_name="audit_events")
    action = models.CharField(max_length=80)
    entity_type = models.CharField(max_length=40)
    entity_id = models.CharField(max_length=64)
    metadata_json = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class SkillCircle(models.Model):
    STATUSES = [(x, x) for x in ("open", "cancelled", "completed")]
    host = models.ForeignKey(User, models.CASCADE, related_name="hosted_circles")
    topic = models.CharField(max_length=120)
    area_label = models.CharField(max_length=120, blank=True)
    is_online = models.BooleanField(default=False)
    capacity = models.PositiveSmallIntegerField(default=10)
    starts_at = models.DateTimeField()
    status = models.CharField(max_length=20, choices=STATUSES, default="open")
    created_at = models.DateTimeField(auto_now_add=True)


class CircleMembership(models.Model):
    STATUSES = [(x, x) for x in ("confirmed", "waitlisted", "cancelled")]
    circle = models.ForeignKey(SkillCircle, models.CASCADE, related_name="memberships")
    user = models.ForeignKey(User, models.CASCADE, related_name="circle_memberships")
    status = models.CharField(max_length=20, choices=STATUSES, default="confirmed")
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["circle", "user"], name="one_circle_membership_per_user")]


class DisputeCase(models.Model):
    REASONS = [(x, x) for x in ("no_show", "unsafe_behavior", "misrepresented_skill", "credit_dispute", "other")]
    STATUSES = [(x, x) for x in ("open", "reviewing", "resolved", "dismissed")]
    request = models.ForeignKey(ExchangeRequest, models.CASCADE, related_name="disputes")
    opened_by = models.ForeignKey(User, models.CASCADE, related_name="opened_disputes")
    reason = models.CharField(max_length=50, choices=REASONS)
    details = models.TextField(max_length=2000, blank=True)
    status = models.CharField(max_length=20, choices=STATUSES, default="open")
    resolution_notes = models.TextField(blank=True)
    resolved_by = models.ForeignKey(User, models.SET_NULL, null=True, blank=True, related_name="resolved_disputes")
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)


class CircleEvent(models.Model):
    STATUSES = [(x, x) for x in ("open", "cancelled", "completed")]
    host = models.ForeignKey(User, models.CASCADE, related_name="hosted_events")
    title = models.CharField(max_length=120)
    description = models.TextField(max_length=2000, blank=True)
    area_label = models.CharField(max_length=120, blank=True)
    is_online = models.BooleanField(default=False)
    capacity = models.PositiveSmallIntegerField(default=20)
    starts_at = models.DateTimeField()
    status = models.CharField(max_length=20, choices=STATUSES, default="open")
    created_at = models.DateTimeField(auto_now_add=True)


class EventRegistration(models.Model):
    STATUSES = [(x, x) for x in ("confirmed", "waitlisted", "cancelled")]
    event = models.ForeignKey(CircleEvent, models.CASCADE, related_name="registrations")
    user = models.ForeignKey(User, models.CASCADE, related_name="event_registrations")
    status = models.CharField(max_length=20, choices=STATUSES, default="confirmed")
    registered_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["event", "user"], name="one_event_registration_per_user")]
