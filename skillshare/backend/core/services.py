from decimal import Decimal
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError
from .models import AuditEvent, CircleMembership, CircleEvent, CreditLedgerEntry, EventRegistration, ExchangeRequest, SafetyReport, SkillCircle


REQUEST_TRANSITIONS = {
    "accept": ("pending", "accepted"),
    "decline": ("pending", "rejected"),
}


def audit(actor, action, entity, metadata=None):
    return AuditEvent.objects.create(
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        action=action,
        entity_type=entity.__class__.__name__,
        entity_id=str(entity.pk),
        metadata_json=metadata or {},
    )


@transaction.atomic
def transition_request(request_id, actor, action, **attrs):
    request = ExchangeRequest.objects.select_for_update().select_related("sender", "skill__owner").get(pk=request_id)
    requester, provider = request.sender_id == actor.pk, request.skill.owner_id == actor.pk
    if action in REQUEST_TRANSITIONS:
        expected, target = REQUEST_TRANSITIONS[action]
        if not provider:
            raise PermissionDenied("Only the skill owner can accept or decline.")
        if request.status != expected:
            raise ValidationError({"status": f"Cannot {action} a request in {request.status} state."})
        request.status = target
    elif action == "cancel":
        if not (requester or provider):
            raise PermissionDenied("Only exchange participants can cancel.")
        if request.status not in {"pending", "accepted", "scheduled"}:
            raise ValidationError({"status": f"Cannot cancel a request in {request.status} state."})
        request.status = "cancelled"
        request.cancel_reason = attrs.get("cancel_reason", "")
    elif action == "schedule":
        if not provider:
            raise PermissionDenied("Only the skill owner can schedule an exchange.")
        if request.status != "accepted":
            raise ValidationError({"status": "Only accepted exchanges can be scheduled."})
        scheduled_for = attrs.get("scheduled_for")
        if not scheduled_for:
            raise ValidationError({"scheduled_for": "A date and time are required."})
        request.status = "scheduled"
        request.scheduled_for = scheduled_for
    elif action == "confirm_complete":
        if not (requester or provider):
            raise PermissionDenied("Only exchange participants can confirm completion.")
        if request.status not in {"accepted", "scheduled"}:
            raise ValidationError({"status": "Only accepted or scheduled requests can be completed."})
        if requester:
            request.requester_confirmed = True
        if provider:
            request.provider_confirmed = True
        if request.requester_confirmed and request.provider_confirmed:
            request.status = "completed"
    else:
        raise ValidationError({"action": "Unknown request action."})
    request.save()
    if request.status == "completed" and request.skill.exchange_mode == "credits":
        settle_credits(request)
    audit(actor, f"request.{action}", request, {"status": request.status})
    return request


@transaction.atomic
def settle_credits(request):
    request = ExchangeRequest.objects.select_for_update().select_related("skill").get(pk=request.pk)
    if request.status != "completed" or request.skill.exchange_mode != "credits":
        raise ValidationError("Credits settle only for completed credit exchanges.")
    amount = request.credits_agreed
    if amount <= 0:
        raise ValidationError({"credits_agreed": "A positive credit amount is required."})
    key = f"settle:{request.pk}:v1"
    if CreditLedgerEntry.objects.filter(idempotency_key__startswith=key).exists():
        return
    users = get_user_model().objects.select_for_update().filter(pk__in=[request.sender_id, request.skill.owner_id]).order_by("pk")
    list(users)
    balance = CreditLedgerEntry.objects.filter(user=request.sender).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    if balance < amount:
        raise ValidationError({"credits_agreed": "The requester does not have enough credits."})
    CreditLedgerEntry.objects.create(user=request.sender, request=request, entry_type="settlement_debit", amount=-amount, idempotency_key=f"{key}:debit")
    CreditLedgerEntry.objects.create(user=request.skill.owner, request=request, entry_type="settlement_credit", amount=amount, idempotency_key=f"{key}:credit")
    audit(None, "ledger.settled", request, {"amount": str(amount)})


@transaction.atomic
def signup_grant(user):
    entry, created = CreditLedgerEntry.objects.get_or_create(
        idempotency_key=f"signup:{user.pk}:v1",
        defaults={"user": user, "entry_type": "signup_grant", "amount": Decimal("2.00"), "note": "New member starter credits"},
    )
    if created:
        audit(user, "user.registered", user, {})
    return entry


def deterministic_skill_draft(notes):
    if not isinstance(notes, str) or len(notes) > 4000:
        raise ValidationError({"notes": "Notes must be text no longer than 4000 characters."})
    text = " ".join(notes.split())
    if len(text) < 10:
        raise ValidationError({"notes": "Add at least 10 characters describing what you can teach."})
    lowered = text.lower()
    category = next((name for words, name in [(("python", "code", "program"), "coding"), (("language", "spanish", "english"), "languages"), (("piano", "guitar", "music"), "music"), (("cook", "baking", "recipe"), "cooking"), (("repair", "fix", "electronics"), "repairs")] if any(word in lowered for word in words)), "other")
    return {"title": text[:120].rstrip(" ."), "category": category, "level": "Beginner", "duration_minutes": 60, "description": text if len(text) >= 10 else f"Learn about {text}", "session_outline": ["Discuss goals and experience", "Practice the core skill", "Review and plan next steps"], "requires_user_confirmation": True}


def risk_score(text):
    if not isinstance(text, str) or len(text) > 10000:
        raise ValidationError({"text": "Text must be no longer than 10000 characters."})
    lowered = text.lower()
    reasons = []
    if any(token in lowered for token in ("password", "verify your account", "send your code")):
        reasons.append("credential_request")
    if any(token in lowered for token in ("pay outside", "wire transfer", "gift card", "upi")):
        reasons.append("off_platform_payment")
    if sum(lowered.count(token) for token in ("http://", "https://", "bit.ly", "tinyurl")) > 1:
        reasons.append("multiple_links")
    score = min(1.0, 0.4 * len(reasons))
    return {"score": score, "reasons": reasons, "flagged": score >= 0.75}


@transaction.atomic
def join_circle(circle_id, user):
    circle = SkillCircle.objects.select_for_update().get(pk=circle_id)
    if circle.status != "open":
        raise ValidationError("This circle is not open for joining.")
    membership = CircleMembership.objects.filter(circle=circle, user=user).first()
    if membership and membership.status != "cancelled":
        return membership
    confirmed = circle.memberships.filter(status="confirmed").count()
    status = "confirmed" if confirmed < circle.capacity else "waitlisted"
    if membership:
        membership.status, membership.joined_at = status, timezone.now()
        membership.save(update_fields=["status", "joined_at"])
    else:
        membership = CircleMembership.objects.create(circle=circle, user=user, status=status)
    audit(user, "circle.joined", circle, {"status": status})
    return membership


@transaction.atomic
def leave_circle(circle_id, user):
    circle = SkillCircle.objects.select_for_update().get(pk=circle_id)
    membership = CircleMembership.objects.select_for_update().filter(circle=circle, user=user, status__in=["confirmed", "waitlisted"]).first()
    if not membership:
        raise ValidationError("You are not an active member of this circle.")
    promote = membership.status == "confirmed"
    membership.status = "cancelled"
    membership.save(update_fields=["status"])
    if promote:
        next_member = circle.memberships.select_for_update().filter(status="waitlisted").order_by("joined_at").first()
        if next_member:
            next_member.status = "confirmed"
            next_member.save(update_fields=["status"])
    return membership


@transaction.atomic
def register_event(event_id, user):
    event = CircleEvent.objects.select_for_update().get(pk=event_id)
    if event.status != "open":
        raise ValidationError("This event is not open for registration.")
    registration = EventRegistration.objects.filter(event=event, user=user).first()
    if registration and registration.status != "cancelled":
        return registration
    active = event.registrations.filter(status="confirmed").count()
    status = "confirmed" if active < event.capacity else "waitlisted"
    if registration:
        registration.status = status
        registration.registered_at = timezone.now()
        registration.save(update_fields=["status", "registered_at"])
    else:
        registration = EventRegistration.objects.create(event=event, user=user, status=status)
    audit(user, "event.registered", event, {"status": status})
    return registration


@transaction.atomic
def cancel_event_registration(event_id, user):
    event = CircleEvent.objects.select_for_update().get(pk=event_id)
    registration = EventRegistration.objects.select_for_update().filter(event=event, user=user, status__in=["confirmed", "waitlisted"]).first()
    if not registration:
        raise ValidationError("No active registration was found.")
    promote = registration.status == "confirmed"
    registration.status = "cancelled"
    registration.save(update_fields=["status"])
    if promote:
        next_registration = event.registrations.select_for_update().filter(status="waitlisted").order_by("registered_at").first()
        if next_registration:
            next_registration.status = "confirmed"
            next_registration.save(update_fields=["status"])
    return registration
