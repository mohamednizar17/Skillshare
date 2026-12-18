from decimal import Decimal
from django.db import migrations
from django.db.models import Q


def backfill_existing_data(apps, schema_editor):
    User = apps.get_model("auth", "User")
    Ledger = apps.get_model("core", "CreditLedgerEntry")
    Message = apps.get_model("core", "Message")
    Request = apps.get_model("core", "ExchangeRequest")
    db = schema_editor.connection.alias

    for user in User.objects.using(db).all().iterator():
        Ledger.objects.using(db).get_or_create(
            idempotency_key=f"signup:{user.pk}:v1",
            defaults={"user_id": user.pk, "entry_type": "signup_grant", "amount": Decimal("2.00"), "note": "New member starter credits"},
        )

    for message in Message.objects.using(db).filter(request__isnull=True).iterator():
        candidates = Request.objects.using(db).filter(status__in=["accepted", "scheduled", "completed"]).filter(
            (Q(sender_id=message.sender_id) & Q(skill__owner_id=message.receiver_id))
            | (Q(sender_id=message.receiver_id) & Q(skill__owner_id=message.sender_id))
        )
        if candidates.count() == 1:
            message.request_id = candidates.first().pk
            message.save(using=db, update_fields=["request"])


def reverse_noop(apps, schema_editor):
    # Starter grants and links are retained when rolling back to avoid deleting user accounting data.
    pass


class Migration(migrations.Migration):
    dependencies = [("core", "0003_auditevent_circleevent_circlemembership_and_more")]
    operations = [migrations.RunPython(backfill_existing_data, reverse_noop)]
