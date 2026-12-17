from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.db.models import Q
from rest_framework import serializers as s, viewsets, generics, permissions
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from .models import Profile, Skill, ExchangeRequest, Message

class Register(s.ModelSerializer):
    password = s.CharField(write_only=True, validators=[validate_password])
    class Meta:
        model, fields = User, ["username", "email", "password"]
    def create(self, data):
        user = User.objects.create_user(**data)
        Profile.objects.create(user=user)
        return user

class Me(s.ModelSerializer):
    username = s.CharField(source="user.username", read_only=True)
    is_staff = s.BooleanField(source="user.is_staff", read_only=True)
    class Meta:
        model, fields = Profile, ["user", "username", "is_staff", "location", "bio"]
        read_only_fields = ["user"]

class SkillS(s.ModelSerializer):
    owner_name = s.CharField(source="owner.username", read_only=True)
    location = s.CharField(source="owner.profile.location", read_only=True, default="")
    class Meta:
        model, fields = Skill, "__all__"
        read_only_fields = ["owner"]

class RequestS(s.ModelSerializer):
    sender_name = s.CharField(source="sender.username", read_only=True)
    owner = s.IntegerField(source="skill.owner_id", read_only=True)
    owner_name = s.CharField(source="skill.owner.username", read_only=True)
    skill_title = s.CharField(source="skill.title", read_only=True)
    class Meta:
        model, fields = ExchangeRequest, "__all__"
        read_only_fields = ["sender"]
    def validate(self, data):
        me = self.context["request"].user
        if self.instance:
            if self.instance.skill.owner != me:
                raise PermissionDenied("Only the skill owner can respond.")
            if set(data) != {"status"}:
                raise s.ValidationError("Only status can be changed.")
            return data
        if data["skill"].owner == me:
            raise s.ValidationError("You cannot request your own skill.")
        if ExchangeRequest.objects.filter(sender=me, skill=data["skill"], status="pending").exists():
            raise s.ValidationError("You already have a pending request.")
        data["status"] = "pending"
        return data

class MessageS(s.ModelSerializer):
    sender_name = s.CharField(source="sender.username", read_only=True)
    receiver_name = s.CharField(source="receiver.username", read_only=True)
    class Meta:
        model, fields = Message, "__all__"
        read_only_fields = ["sender"]
    def validate_receiver(self, user):
        if user == self.context["request"].user:
            raise s.ValidationError("You cannot message yourself.")
        return user

class RegisterView(generics.CreateAPIView):
    serializer_class, permission_classes, authentication_classes = Register, [permissions.AllowAny], []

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
        if q := p.get("q"):
            qs = qs.filter(Q(title__icontains=q) | Q(description__icontains=q) | Q(category__icontains=q) | Q(owner__profile__location__icontains=q))
        return qs.filter(level=p["level"]) if p.get("level") else qs
    def perform_create(self, ser):
        ser.save(owner=self.request.user)
    def check_object_permissions(self, request, obj):
        super().check_object_permissions(request, obj)
        if request.method not in permissions.SAFE_METHODS and obj.owner != request.user and not request.user.is_staff:
            raise PermissionDenied("This is not your skill.")

class Requests(viewsets.ModelViewSet):
    serializer_class = RequestS
    def get_queryset(self):
        u = self.request.user
        return ExchangeRequest.objects.filter(Q(sender=u) | Q(skill__owner=u)).order_by("-id")
    def perform_create(self, ser):
        ser.save(sender=self.request.user)
    def perform_destroy(self, obj):
        if obj.sender != self.request.user:
            raise PermissionDenied("Only the sender can cancel.")
        obj.delete()

class Messages(viewsets.ModelViewSet):
    serializer_class, http_method_names = MessageS, ["get", "post", "delete"]
    def get_queryset(self):
        u = self.request.user
        return Message.objects.filter(Q(sender=u) | Q(receiver=u)).order_by("id")
    def perform_create(self, ser):
        ser.save(sender=self.request.user)
    def perform_destroy(self, obj):
        if obj.sender != self.request.user:
            raise PermissionDenied("Only the sender can delete.")
        obj.delete()

class Stats(generics.GenericAPIView):
    permission_classes = [permissions.IsAdminUser]
    def get(self, request):
        return Response({"users": User.objects.count(), "skills": Skill.objects.count(), "requests": ExchangeRequest.objects.count(), "messages": Message.objects.count()})
