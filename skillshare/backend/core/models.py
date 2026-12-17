from django.conf import settings
from django.db import models
User = settings.AUTH_USER_MODEL

class Profile(models.Model):
    user = models.OneToOneField(User, models.CASCADE, related_name="profile")
    location = models.CharField(max_length=100, blank=True)
    bio = models.TextField(blank=True, max_length=500)

class Skill(models.Model):
    owner = models.ForeignKey(User, models.CASCADE, related_name="skills")
    title = models.CharField(max_length=100)
    category = models.CharField(max_length=50)
    level = models.CharField(max_length=20, choices=[(x, x) for x in ("Beginner", "Intermediate", "Expert")])
    description = models.TextField(max_length=1000)

class ExchangeRequest(models.Model):
    sender = models.ForeignKey(User, models.CASCADE, related_name="sent_requests")
    skill = models.ForeignKey(Skill, models.CASCADE, related_name="requests")
    note = models.CharField(max_length=300)
    status = models.CharField(max_length=10, default="pending", choices=[(x, x) for x in ("pending", "accepted", "rejected")])

class Message(models.Model):
    sender = models.ForeignKey(User, models.CASCADE, related_name="sent")
    receiver = models.ForeignKey(User, models.CASCADE, related_name="received")
    body = models.TextField(max_length=1000)
    created = models.DateTimeField(auto_now_add=True)
