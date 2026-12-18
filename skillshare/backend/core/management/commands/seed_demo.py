from datetime import timedelta
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from core.models import CircleEvent, CircleMembership, EventRegistration, ExchangeRequest, Message, Profile, Skill, SkillCircle
from core.services import signup_grant


SAMPLE_PEOPLE = [
    {"username": "maya.chen", "city": "Portland", "area_label": "Alberta Arts District", "bio": "Photographer, printmaker, and collector of small creative rituals."},
    {"username": "leo.martin", "city": "Portland", "area_label": "Sellwood", "bio": "Software engineer who loves making technology feel approachable."},
    {"username": "nina.patel", "city": "Portland", "area_label": "Buckman", "bio": "Home cook sharing recipes, techniques, and the occasional kitchen shortcut."},
    {"username": "sam.rivera", "city": "Portland", "area_label": "Mississippi", "bio": "Musician and patient guitar teacher. Everyone starts somewhere."},
]

SAMPLE_SKILLS = [
    ("maya.chen", "Street photography after dark", "design", "Intermediate", "Learn how to find light, compose with confidence, and capture the city after sunset.", "swap", "in_person", 75, "photography,creative,night"),
    ("leo.martin", "Python for curious beginners", "coding", "Beginner", "Build a tiny useful program while learning variables, loops, and the joy of debugging.", "free", "online", 60, "python,programming,beginner"),
    ("nina.patel", "Weeknight cooking without a recipe", "cooking", "Beginner", "Build flavor by feel and learn a flexible method for turning pantry staples into dinner.", "swap", "in_person", 90, "cooking,food,confidence"),
    ("sam.rivera", "Guitar foundations and first songs", "music", "Beginner", "Get comfortable with your instrument, learn a few chords, and leave with a song to play.", "credits", "hybrid", 60, "guitar,music,practice"),
]
SAMPLE_PASSWORD = "SkillShare!2026"


class Command(BaseCommand):
    help = "Create or refresh fictional sample accounts, skills, circles, and events for local showcasing."

    @transaction.atomic
    def handle(self, *args, **options):
        User = get_user_model()
        users = {}
        for item in SAMPLE_PEOPLE:
            user, created = User.objects.get_or_create(username=item["username"], defaults={"email": f"{item['username'].replace('.', '_')}@example.test"})
            user.set_password(SAMPLE_PASSWORD)
            user.save(update_fields=["password"])
            profile, _ = Profile.objects.get_or_create(user=user)
            profile.city = item["city"]
            profile.area_label = item["area_label"]
            profile.location_visibility = "area_only"
            profile.bio = item["bio"]
            profile.save(update_fields=["city", "area_label", "location_visibility", "bio"])
            signup_grant(user)
            users[item["username"]] = user

        for owner, title, category, level, description, exchange_mode, delivery_mode, duration, tags in SAMPLE_SKILLS:
            Skill.objects.update_or_create(
                owner=users[owner], title=title,
                defaults={"category": category, "level": level, "description": description, "exchange_mode": exchange_mode, "delivery_mode": delivery_mode, "duration_minutes": duration, "tags": tags, "is_active": True},
            )

        sample_skill = Skill.objects.get(owner=users["sam.rivera"], title="Guitar foundations and first songs")
        exchange, _ = ExchangeRequest.objects.get_or_create(sender=users["maya.chen"], skill=sample_skill, defaults={"note": "I can trade a relaxed photo walk and help you get more comfortable composing shots.", "status": "accepted"})
        Message.objects.get_or_create(request=exchange, sender=users["maya.chen"], receiver=users["sam.rivera"], body="A photo walk sounds great. What weekend works for you?")

        now = timezone.now()
        circle, _ = SkillCircle.objects.get_or_create(host=users["leo.martin"], topic="Tiny tools in Python", defaults={"area_label": "Pearl District", "is_online": True, "capacity": 8, "starts_at": now + timedelta(days=5)})
        CircleMembership.objects.get_or_create(circle=circle, user=users["maya.chen"], defaults={"status": "confirmed"})
        event, _ = CircleEvent.objects.get_or_create(host=users["nina.patel"], title="A relaxed neighborhood dumpling night", defaults={"description": "Fold, cook, taste, and take home a few new techniques.", "area_label": "Buckman", "capacity": 12, "starts_at": now + timedelta(days=8)})
        EventRegistration.objects.get_or_create(event=event, user=users["sam.rivera"], defaults={"status": "confirmed"})
        self.stdout.write(self.style.SUCCESS(f"Sample community content is ready. Sign in as maya.chen with password {SAMPLE_PASSWORD}. Other sample usernames use the same password."))
