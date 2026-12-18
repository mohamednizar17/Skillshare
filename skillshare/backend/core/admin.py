from django.contrib import admin
from .models import (AuditEvent, CircleEvent, CircleMembership, CreditLedgerEntry, DisputeCase,
					 EventRegistration, Profile, SafetyReport, SessionReview, Skill, SkillCircle,
					 ExchangeRequest, Message)

admin.site.register([Profile, Skill, ExchangeRequest, Message, CreditLedgerEntry, SessionReview,
					 SafetyReport, SkillCircle, CircleMembership, DisputeCase,
					 CircleEvent, EventRegistration])

@admin.register(AuditEvent)
class AuditEventAdmin(admin.ModelAdmin):
	list_display = ("id", "action", "entity_type", "entity_id", "actor", "created_at")
	readonly_fields = ("actor", "action", "entity_type", "entity_id", "metadata_json", "created_at")

	def has_add_permission(self, request):
		return False

	def has_change_permission(self, request, obj=None):
		return False

	def has_delete_permission(self, request, obj=None):
		return False
