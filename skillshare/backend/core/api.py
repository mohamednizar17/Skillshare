from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from decimal import Decimal
from datetime import timedelta
from django.db import transaction
from django.db.models import Q, Sum, Count, Avg
from django.utils import timezone
from django.shortcuts import get_object_or_404
from rest_framework import serializers as s, viewsets, generics, permissions, status
from rest_framework.decorators import action
from rest_framework.exceptions import APIException, PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle, UserRateThrottle
from .models import (AuditEvent, CircleEvent, CircleMembership, CreditLedgerEntry, DisputeCase, EventRegistration,
                     Profile, SafetyReport, SessionReview, Skill, SkillCircle, ExchangeRequest, Message)
from .services import (audit, cancel_event_registration, deterministic_skill_draft, join_circle, leave_circle,
                       register_event, risk_score, settle_credits, signup_grant, transition_request)

class Conflict(APIException):
    status_code = 409
    default_detail = "This action conflicts with the current resource state."
    default_code = "conflict"

class MessageThrottle(UserRateThrottle):
    scope = "messages"

class Register(s.ModelSerializer):
    password = s.CharField(write_only=True, validators=[validate_password])
    class Meta:
        model, fields = User, ["username", "email", "password"]
    def create(self, data):
        with transaction.atomic():
            user = User.objects.create_user(**data)
            Profile.objects.create(user=user)
            signup_grant(user)
            return user

class Me(s.ModelSerializer):
    username = s.CharField(source="user.username", read_only=True)
    is_staff = s.BooleanField(source="user.is_staff", read_only=True)
    class Meta:
        model, fields = Profile, ["user", "username", "is_staff", "location", "bio", "city", "area_label", "geohash_6", "radius_km", "location_visibility", "is_verified", "is_suspended", "suspension_reason"]
        read_only_fields = ["user", "is_verified", "is_suspended", "suspension_reason"]

    def validate_geohash_6(self, value):
        if value and len(value) != 6:
            raise s.ValidationError("Use a six-character coarse geohash.")
        return value

    def validate_radius_km(self, value):
        if not 1 <= value <= 50:
            raise s.ValidationError("Radius must be between 1 and 50 km.")
        return value

class SkillS(s.ModelSerializer):
    owner_name = s.CharField(source="owner.username", read_only=True)
    location = s.SerializerMethodField()
    city = s.SerializerMethodField()
    area_label = s.SerializerMethodField()
    geohash_6 = s.SerializerMethodField()
    radius_bucket = s.SerializerMethodField()
    class Meta:
        model, fields = Skill, "__all__"
        read_only_fields = ["owner", "version", "created_at", "updated_at", "is_active"]

    def get_location(self, obj):
        profile = getattr(obj.owner, "profile", None)
        if not profile or profile.location_visibility == "online_only":
            return ""
        return profile.area_label if profile.location_visibility == "area_only" else profile.city

    def get_city(self, obj):
        profile = getattr(obj.owner, "profile", None)
        return profile.city if profile and profile.location_visibility != "online_only" else ""

    def get_area_label(self, obj):
        profile = getattr(obj.owner, "profile", None)
        return profile.area_label if profile and profile.location_visibility == "area_only" else ""

    def get_geohash_6(self, obj):
        profile = getattr(obj.owner, "profile", None)
        return profile.geohash_6 if profile and profile.location_visibility == "area_only" else ""

    def get_radius_bucket(self, obj):
        profile = getattr(obj.owner, "profile", None)
        if not profile or profile.location_visibility == "online_only":
            return "online"
        return "within 2 km" if profile.radius_km <= 2 else "within 5 km" if profile.radius_km <= 5 else "within 50 km"

    def validate_title(self, value):
        value = value.strip()
        if len(value) < 3:
            raise s.ValidationError("Title must contain at least 3 characters.")
        return value

    def validate_description(self, value):
        value = value.strip()
        if len(value) < 10:
            raise s.ValidationError("Description must contain at least 10 characters.")
        return value

class RequestS(s.ModelSerializer):
    sender_name = s.CharField(source="sender.username", read_only=True)
    owner = s.IntegerField(source="skill.owner_id", read_only=True)
    owner_name = s.CharField(source="skill.owner.username", read_only=True)
    skill_title = s.CharField(source="skill.title", read_only=True)
    class Meta:
        model, fields = ExchangeRequest, "__all__"
        read_only_fields = ["sender", "requester_confirmed", "provider_confirmed", "scheduled_for", "cancel_reason", "created_at", "updated_at"]
    def validate(self, data):
        me = self.context["request"].user
        if self.instance:
            if self.instance.skill.owner != me:
                raise PermissionDenied("Only the skill owner can respond.")
            if not set(data).issubset({"status", "scheduled_for", "cancel_reason", "credits_agreed"}):
                raise s.ValidationError("Only request lifecycle fields can be changed.")
            if "status" in data and (self.instance.status != "pending" or data["status"] not in {"accepted", "rejected"}):
                raise Conflict("Only pending requests can be accepted or rejected.")
            if "status" in data and len(data) != 1:
                raise s.ValidationError("Change request status separately from other fields.")
            if "credits_agreed" in data and (data["credits_agreed"] <= 0 or self.instance.skill.exchange_mode != "credits"):
                raise s.ValidationError({"credits_agreed": "A positive amount is valid only for credit exchanges."})
            return data
        if data["skill"].owner == me:
            raise s.ValidationError("You cannot request your own skill.")
        if not data["skill"].is_active:
            raise s.ValidationError({"skill": "This skill is not active."})
        if ExchangeRequest.objects.filter(sender=me, skill=data["skill"], status="pending").exists():
            raise Conflict("You already have a pending request for this skill.")
        data["status"] = "pending"
        if data["skill"].exchange_mode == "credits":
            amount = data.get("credits_agreed", 0)
            if amount <= 0:
                raise s.ValidationError({"credits_agreed": "A positive amount is required for credit exchanges."})
        elif data.get("credits_agreed", 0) > 0:
            raise s.ValidationError({"credits_agreed": "Credits can be agreed only for a credit-mode skill."})
        return data

class MessageS(s.ModelSerializer):
    sender_name = s.CharField(source="sender.username", read_only=True)
    receiver_name = s.CharField(source="receiver.username", read_only=True)
    class Meta:
        model, fields = Message, "__all__"
        read_only_fields = ["sender", "request", "risk_flag", "read_at", "created"]
    def validate_receiver(self, user):
        sender = self.context["request"].user
        if user == sender:
            raise s.ValidationError("You cannot message yourself.")
        participants = ExchangeRequest.objects.filter(
            status__in=["accepted", "scheduled", "completed"],
        ).filter(
            (Q(sender=sender) & Q(skill__owner=user))
            | (Q(sender=user) & Q(skill__owner=sender))
        ).exists()
        if not participants:
            raise PermissionDenied("Messages are available only to participants in an accepted exchange.")
        return user

class ReviewS(s.ModelSerializer):
    class Meta:
        model, fields = SessionReview, "__all__"
        read_only_fields = ["reviewer", "reviewee", "created_at"]

    def validate(self, data):
        req = data["request"]
        user = self.context["request"].user
        if req.status != "completed":
            raise ValidationError("Reviews are available only after an exchange is completed.")
        if user not in (req.sender, req.skill.owner):
            raise PermissionDenied("Only exchange participants can review each other.")
        data["reviewee"] = req.skill.owner if user == req.sender else req.sender
        return data

    def validate_rating(self, value):
        if not 1 <= value <= 5:
            raise s.ValidationError("Rating must be between 1 and 5.")
        return value

    def create(self, data):
        review = super().create(data)
        audit(self.context["request"].user, "review.created", review)
        return review

class ReportS(s.ModelSerializer):
    class Meta:
        model, fields = SafetyReport, "__all__"
        read_only_fields = ["reporter", "status", "resolution_notes", "resolved_by", "created_at", "resolved_at"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.context.get("request") and self.context["request"].user.is_staff:
            for name in ("status", "resolution_notes"):
                self.fields[name].read_only = False

class DisputeS(s.ModelSerializer):
    class Meta:
        model, fields = DisputeCase, "__all__"
        read_only_fields = ["opened_by", "status", "resolution_notes", "resolved_by", "created_at", "resolved_at"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.context.get("request") and self.context["request"].user.is_staff:
            for name in ("status", "resolution_notes"):
                self.fields[name].read_only = False

    def validate_request(self, req):
        user = self.context["request"].user
        if user not in (req.sender, req.skill.owner) or req.status not in {"accepted", "scheduled", "completed"}:
            raise ValidationError("Disputes require a participant and an accepted or completed exchange.")
        return req

class CircleS(s.ModelSerializer):
    host_name = s.CharField(source="host.username", read_only=True)
    confirmed_count = s.SerializerMethodField()
    class Meta:
        model, fields = SkillCircle, "__all__"
        read_only_fields = ["host", "created_at"]
    def get_confirmed_count(self, obj):
        return obj.memberships.filter(status="confirmed").count()

class CircleMembershipS(s.ModelSerializer):
    class Meta:
        model, fields = CircleMembership, "__all__"
        read_only_fields = ["user", "status", "joined_at"]

class EventS(s.ModelSerializer):
    host_name = s.CharField(source="host.username", read_only=True)
    confirmed_count = s.SerializerMethodField()
    class Meta:
        model, fields = CircleEvent, "__all__"
        read_only_fields = ["host", "created_at"]
    def get_confirmed_count(self, obj):
        return obj.registrations.filter(status="confirmed").count()

class EventRegistrationS(s.ModelSerializer):
    class Meta:
        model, fields = EventRegistration, "__all__"
        read_only_fields = ["user", "status", "registered_at"]

class PublicProfileS(s.ModelSerializer):
    username = s.CharField(source="user.username", read_only=True)
    skills = s.SerializerMethodField()
    reviews_received = s.SerializerMethodField()
    average_rating = s.SerializerMethodField()
    class Meta:
        model, fields = Profile, ["username", "bio", "city", "area_label", "location_visibility", "is_verified", "skills", "reviews_received", "average_rating"]
    def to_representation(self, instance):
        data = super().to_representation(instance)
        if instance.location_visibility == "online_only":
            data["city"] = ""
            data["area_label"] = ""
        elif instance.location_visibility == "city_only":
            data["area_label"] = ""
        return data
    def get_reviews_received(self, instance):
        return instance.user.received_reviews.count()
    def get_average_rating(self, instance):
        return instance.user.received_reviews.aggregate(value=Avg("rating"))["value"]
    def get_skills(self, instance):
        return SkillS(instance.user.skills.filter(is_active=True), many=True, context=self.context).data

class RegisterView(generics.CreateAPIView):
    serializer_class, permission_classes, authentication_classes, throttle_classes = Register, [permissions.AllowAny], [], [AnonRateThrottle]

class MeView(generics.RetrieveUpdateAPIView):
    serializer_class = Me
    def get_object(self):
        return Profile.objects.get_or_create(user=self.request.user)[0]
    def delete(self, request):  # logout
        request.auth.delete()
        return Response(status=204)

class Skills(viewsets.ModelViewSet):
    serializer_class = SkillS
    def get_queryset(self):
        qs, p = Skill.objects.select_related("owner__profile").order_by("-id"), self.request.query_params
        if not self.request.user.is_staff:
            qs = qs.filter(Q(is_active=True) | Q(owner=self.request.user))
        if q := p.get("q"):
            qs = qs.filter(Q(title__icontains=q) | Q(description__icontains=q) | Q(category__icontains=q) | Q(tags__icontains=q) | Q(owner__profile__area_label__icontains=q) | Q(owner__profile__city__icontains=q))
        if p.get("category"):
            qs = qs.filter(category__iexact=p["category"])
        if p.get("mode"):
            qs = qs.filter(exchange_mode=p["mode"])
        if p.get("delivery"):
            qs = qs.filter(delivery_mode=p["delivery"])
        return qs.filter(level=p["level"]) if p.get("level") else qs
    def perform_create(self, ser):
        ser.save(owner=self.request.user)
        audit(self.request.user, "skill.created", ser.instance)

    def perform_update(self, ser):
        ser.save()
        audit(self.request.user, "skill.updated", ser.instance)

    def perform_destroy(self, obj):
        obj.is_active = False
        obj.save(update_fields=["is_active", "updated_at", "version"])
        audit(self.request.user, "skill.archived", obj)
    def check_object_permissions(self, request, obj):
        super().check_object_permissions(request, obj)
        if request.method not in permissions.SAFE_METHODS and obj.owner != request.user and not request.user.is_staff:
            raise PermissionDenied("This is not your skill.")

class Requests(viewsets.ModelViewSet):
    serializer_class = RequestS
    def get_queryset(self):
        u = self.request.user
        return ExchangeRequest.objects.filter(Q(sender=u) | Q(skill__owner=u)).order_by("-id")
    @transaction.atomic
    def perform_create(self, ser):
        skill = Skill.objects.select_for_update().get(pk=ser.validated_data["skill"].pk)
        if not skill.is_active:
            raise ValidationError({"skill": "This skill is inactive."})
        if ExchangeRequest.objects.filter(sender=self.request.user, skill=skill, status="pending").exists():
            raise Conflict("You already have a pending request for this skill.")
        ser.save(sender=self.request.user, skill=skill)
        audit(self.request.user, "request.created", ser.instance)
    def perform_update(self, ser):
        if "status" in ser.validated_data:
            action_name = "accept" if ser.validated_data["status"] == "accepted" else "decline"
            transition_request(ser.instance.pk, self.request.user, action_name)
            ser.instance.refresh_from_db()
        else:
            ser.save()

    @action(detail=True, methods=["post"])
    def schedule(self, request, pk=None):
        try:
            scheduled_for = s.DateTimeField().run_validation(request.data.get("scheduled_for"))
        except s.ValidationError as exc:
            raise ValidationError({"scheduled_for": exc.detail})
        exchange = transition_request(pk, request.user, "schedule", scheduled_for=scheduled_for)
        return Response(self.get_serializer(exchange).data)

    @action(detail=True, methods=["post"])
    def confirm_complete(self, request, pk=None):
        exchange = transition_request(pk, request.user, "confirm_complete")
        return Response(self.get_serializer(exchange).data)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        reason = request.data.get("reason", "")
        if not isinstance(reason, str) or len(reason) > 255:
            raise ValidationError({"reason": "Cancellation reason must be text no longer than 255 characters."})
        exchange = transition_request(pk, request.user, "cancel", cancel_reason=reason)
        return Response(self.get_serializer(exchange).data)
    def perform_destroy(self, obj):
        requester = obj.sender == self.request.user
        provider = obj.skill.owner == self.request.user
        allowed = (obj.status == "pending" and requester) or (obj.status == "accepted" and (requester or provider))
        if not allowed:
            raise PermissionDenied("Only a participant can cancel a pending or accepted request.")
        transition_request(obj.pk, self.request.user, "cancel")

class Messages(viewsets.ModelViewSet):
    serializer_class, http_method_names = MessageS, ["get", "post", "delete"]
    throttle_classes = [MessageThrottle]
    def get_queryset(self):
        u = self.request.user
        qs = Message.objects.filter(Q(sender=u) | Q(receiver=u)).order_by("created")
        peer = self.request.query_params.get("peer")
        if peer:
            qs = qs.filter(Q(sender_id=peer, receiver=u) | Q(sender=u, receiver_id=peer))
        request_id = self.request.query_params.get("request_id")
        if request_id:
            qs = qs.filter(request_id=request_id)
        return qs
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @action(detail=False, methods=["get"])
    def unread_count(self, request):
        return Response({"unread": Message.objects.filter(receiver=request.user, read_at__isnull=True).count()})

    @action(detail=False, methods=["post"])
    def mark_read(self, request):
        updated = Message.objects.filter(receiver=request.user, read_at__isnull=True)
        if request.data.get("peer"):
            updated = updated.filter(sender_id=request.data["peer"])
        count = updated.update(read_at=timezone.now())
        return Response({"marked_read": count})

    def perform_create(self, ser):
        receiver = ser.validated_data["receiver"]
        exchange = ExchangeRequest.objects.filter(status__in=["accepted", "scheduled", "completed"]).filter(
            (Q(sender=self.request.user) & Q(skill__owner=receiver))
            | (Q(sender=receiver) & Q(skill__owner=self.request.user))
        ).order_by("-updated_at").first()
        if not exchange:
            raise PermissionDenied("An accepted exchange is required to send messages.")
        flagged = risk_score(ser.validated_data["body"])["flagged"]
        message = ser.save(sender=self.request.user, request=exchange, risk_flag=flagged)
        if flagged:
            SafetyReport.objects.create(reporter=self.request.user, target_type="message", target_id=message.pk, reason="spam", details="Automated risk flag")
        audit(self.request.user, "message.sent", message, {"request_id": exchange.pk, "risk_flag": flagged})
    def perform_destroy(self, obj):
        if obj.sender != self.request.user:
            raise PermissionDenied("Only the sender can delete.")
        obj.delete()

class Stats(generics.GenericAPIView):
    permission_classes = [permissions.IsAdminUser]
    def get(self, request):
        requests = {row["status"]: row["count"] for row in ExchangeRequest.objects.values("status").annotate(count=Count("id"))}
        total_requests = sum(requests.values())
        resolved_requests = total_requests - requests.get("pending", 0) - requests.get("cancelled", 0)
        accepted_rate = (requests.get("accepted", 0) + requests.get("scheduled", 0) + requests.get("completed", 0)) / resolved_requests if resolved_requests else 0
        day = timezone.now() - timedelta(days=1)
        week = timezone.now() - timedelta(days=7)
        month = timezone.now() - timedelta(days=30)
        return Response({
            "users": {"total": User.objects.count(), "active_last_30d": User.objects.filter(last_login__gte=month).count(), "new_last_7d": User.objects.filter(date_joined__gte=week).count()},
            "skills": {"total_active": Skill.objects.filter(is_active=True).count(), "by_level": {row["level"]: row["count"] for row in Skill.objects.filter(is_active=True).values("level").annotate(count=Count("id"))}},
            "requests": {"total": total_requests, **requests, "acceptance_rate": round(accepted_rate, 3)},
            "messages": {"total": Message.objects.count()},
            "safety": {"open_reports": SafetyReport.objects.filter(status__in=["open", "reviewing"]).count(), "flagged_messages_24h": Message.objects.filter(risk_flag=True, created__gte=day).count()},
        })


class PublicProfile(generics.RetrieveAPIView):
    serializer_class = PublicProfileS
    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    def get_object(self):
        user = get_object_or_404(User, pk=self.kwargs["user_id"])
        return Profile.objects.get_or_create(user=user)[0]


class UserTrust(generics.GenericAPIView):
    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    def get(self, request, user_id):
        user = get_object_or_404(User, pk=user_id)
        profile = Profile.objects.get_or_create(user=user)[0]
        reviews = profile.user.received_reviews
        return Response({"is_verified": profile.is_verified, "review_count": reviews.count(), "average_rating": reviews.aggregate(value=Avg("rating"))["value"], "completed_exchanges": ExchangeRequest.objects.filter(status="completed").filter(Q(sender=profile.user) | Q(skill__owner=profile.user)).count()})


class UserModeration(generics.GenericAPIView):
    permission_classes = [permissions.IsAdminUser]
    def post(self, request, user_id):
        profile = get_object_or_404(Profile, user_id=user_id)
        action_name = request.data.get("action")
        if action_name == "suspend":
            reason = request.data.get("reason", "").strip()
            if not reason or len(reason) > 255:
                raise ValidationError({"reason": "A reason up to 255 characters is required."})
            profile.is_suspended, profile.suspension_reason, profile.suspended_at = True, reason, timezone.now()
            profile.save(update_fields=["is_suspended", "suspension_reason", "suspended_at"])
            audit(request.user, "user.suspended", profile, {"reason": reason})
        elif action_name == "reactivate":
            profile.is_suspended, profile.suspension_reason, profile.suspended_at = False, "", None
            profile.save(update_fields=["is_suspended", "suspension_reason", "suspended_at"])
            audit(request.user, "user.reactivated", profile)
        else:
            raise ValidationError({"action": "Use suspend or reactivate."})
        return Response({"user_id": profile.user_id, "is_suspended": profile.is_suspended})


class Reviews(viewsets.ModelViewSet):
    serializer_class, http_method_names = ReviewS, ["get", "post"]
    def get_queryset(self):
        user = self.request.user
        return SessionReview.objects.filter(Q(reviewer=user) | Q(reviewee=user) | Q(request__sender=user) | Q(request__skill__owner=user)).distinct()
    def perform_create(self, ser):
        ser.save(reviewer=self.request.user)


class Reports(viewsets.ModelViewSet):
    serializer_class, http_method_names = ReportS, ["get", "post", "patch"]
    def get_queryset(self):
        qs = SafetyReport.objects.select_related("reporter", "resolved_by")
        return qs if self.request.user.is_staff else qs.filter(reporter=self.request.user)
    def perform_create(self, ser):
        ser.save(reporter=self.request.user)
        audit(self.request.user, "report.created", ser.instance)
    def perform_update(self, ser):
        if not self.request.user.is_staff:
            raise PermissionDenied("Only staff can resolve reports.")
        ser.save(resolved_by=self.request.user, resolved_at=timezone.now())
        audit(self.request.user, "report.resolved", ser.instance)


class Disputes(viewsets.ModelViewSet):
    serializer_class, http_method_names = DisputeS, ["get", "post", "patch"]
    def get_queryset(self):
        qs = DisputeCase.objects.select_related("request", "opened_by", "resolved_by")
        user = self.request.user
        return qs if user.is_staff else qs.filter(Q(opened_by=user) | Q(request__sender=user) | Q(request__skill__owner=user)).distinct()
    def perform_create(self, ser):
        ser.save(opened_by=self.request.user)
        audit(self.request.user, "dispute.created", ser.instance)
    def perform_update(self, ser):
        if not self.request.user.is_staff:
            raise PermissionDenied("Only staff can resolve disputes.")
        ser.save(resolved_by=self.request.user, resolved_at=timezone.now())
        audit(self.request.user, "dispute.resolved", ser.instance)


class Circles(viewsets.ModelViewSet):
    serializer_class = CircleS
    def get_queryset(self):
        return SkillCircle.objects.select_related("host").order_by("starts_at")
    def perform_create(self, ser):
        if ser.validated_data.get("capacity", 1) < 1:
            raise ValidationError({"capacity": "Capacity must be at least one."})
        ser.save(host=self.request.user)
    def perform_update(self, ser):
        if ser.instance.host != self.request.user and not self.request.user.is_staff:
            raise PermissionDenied("Only the host can edit the circle.")
        ser.save()
    def perform_destroy(self, obj):
        if obj.host != self.request.user and not self.request.user.is_staff:
            raise PermissionDenied("Only the host can cancel the circle.")
        obj.status = "cancelled"
        obj.save(update_fields=["status"])
    @action(detail=True, methods=["post"])
    def join(self, request, pk=None):
        return Response(CircleMembershipS(join_circle(pk, request.user)).data)
    @action(detail=True, methods=["post"])
    def leave(self, request, pk=None):
        return Response(CircleMembershipS(leave_circle(pk, request.user)).data)
    @action(detail=True, methods=["get"])
    def members(self, request, pk=None):
        circle = self.get_object()
        return Response(CircleMembershipS(circle.memberships.select_related("user"), many=True).data)


class Events(viewsets.ModelViewSet):
    serializer_class = EventS
    def get_queryset(self):
        return CircleEvent.objects.select_related("host").order_by("starts_at")
    def perform_create(self, ser):
        if ser.validated_data.get("capacity", 1) < 1:
            raise ValidationError({"capacity": "Capacity must be at least one."})
        ser.save(host=self.request.user)
    def perform_update(self, ser):
        if ser.instance.host != self.request.user and not self.request.user.is_staff:
            raise PermissionDenied("Only the host can edit the event.")
        ser.save()
    def perform_destroy(self, obj):
        if obj.host != self.request.user and not self.request.user.is_staff:
            raise PermissionDenied("Only the host can cancel the event.")
        obj.status = "cancelled"
        obj.save(update_fields=["status"])
    @action(detail=True, methods=["post"])
    def register(self, request, pk=None):
        return Response(EventRegistrationS(register_event(pk, request.user)).data)
    @action(detail=True, methods=["post"])
    def unregister(self, request, pk=None):
        return Response(EventRegistrationS(cancel_event_registration(pk, request.user)).data)


class Credits(generics.GenericAPIView):
    def get(self, request):
        entries = CreditLedgerEntry.objects.filter(user=request.user).order_by("-created_at")
        balance = entries.aggregate(balance=Sum("amount"))["balance"] or 0
        return Response({"balance": balance, "entries": list(entries.values("id", "request_id", "entry_type", "amount", "note", "created_at"))})

    def post(self, request):
        if not request.user.is_staff:
            raise PermissionDenied("Only staff can retry a settlement.")
        try:
            exchange = ExchangeRequest.objects.get(pk=request.data.get("request_id"))
        except (ExchangeRequest.DoesNotExist, TypeError, ValueError):
            raise ValidationError({"request_id": "Provide a valid exchange request ID."})
        settle_credits(exchange)
        return Response({"detail": "Settlement is complete or was already applied."})


class CreditAdjustment(generics.GenericAPIView):
    permission_classes = [permissions.IsAdminUser]
    @transaction.atomic
    def post(self, request):
        try:
            user = User.objects.select_for_update().get(pk=request.data.get("user_id"))
            amount = Decimal(str(request.data.get("amount")))
        except (User.DoesNotExist, TypeError, ValueError, ArithmeticError):
            raise ValidationError({"user_id": "Provide valid user_id and amount values."})
        if amount == 0:
            raise ValidationError({"amount": "Adjustment cannot be zero."})
        if not amount.is_finite() or abs(amount) > Decimal("1000000.00"):
            raise ValidationError({"amount": "Adjustment must be a finite amount up to one million credits."})
        note = str(request.data.get("note", "")).strip()
        external_key = str(request.data.get("idempotency_key", "")).strip()
        if not note or not external_key:
            raise ValidationError({"note": "A reason and idempotency key are required."})
        key = f"staff-adjustment:{user.pk}:{external_key}"
        entry, created = CreditLedgerEntry.objects.get_or_create(
            idempotency_key=key,
            defaults={"user": user, "entry_type": "staff_adjustment", "amount": amount, "note": note},
        )
        if not created and (entry.amount != amount or entry.note != note):
            raise Conflict("The idempotency key was already used for a different adjustment.")
        if created:
            audit(request.user, "ledger.staff_adjustment", entry, {"user_id": user.pk, "amount": str(amount)})
        return Response({"id": entry.pk, "created": created}, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class SkillDraft(generics.GenericAPIView):
    def post(self, request):
        return Response(deterministic_skill_draft(request.data.get("notes", "")))


class RiskCheck(generics.GenericAPIView):
    def post(self, request):
        result = risk_score(request.data.get("text", ""))
        if result["flagged"]:
            report = SafetyReport.objects.create(reporter=request.user, target_type="text", target_id=0, reason="spam", details=", ".join(result["reasons"]))
            audit(request.user, "risk.flagged", report, result)
        return Response(result)
