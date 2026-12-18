from django.contrib import admin
from django.urls import path, include
from rest_framework.authtoken.views import ObtainAuthToken
from rest_framework.routers import DefaultRouter
from core import api

class LoginView(ObtainAuthToken):
    throttle_classes = [api.AnonRateThrottle]

r = DefaultRouter()
for name, view in [("skills", api.Skills), ("requests", api.Requests), ("messages", api.Messages), ("reviews", api.Reviews), ("reports", api.Reports), ("disputes", api.Disputes), ("circles", api.Circles), ("events", api.Events)]:
    r.register(name, view, basename=name)
urlpatterns = [path("admin/", admin.site.urls), path("api/register/", api.RegisterView.as_view()), path("api/login/", LoginView.as_view()), path("api/me/", api.MeView.as_view()), path("api/stats/", api.Stats.as_view()), path("api/users/<int:user_id>/public/", api.PublicProfile.as_view()), path("api/users/<int:user_id>/trust/", api.UserTrust.as_view()), path("api/users/<int:user_id>/moderation/", api.UserModeration.as_view()), path("api/v2/credits/", api.Credits.as_view()), path("api/v2/credits/settle/", api.Credits.as_view()), path("api/v2/credits/adjust/", api.CreditAdjustment.as_view()), path("api/v2/ai/draft-skill/", api.SkillDraft.as_view()), path("api/v2/ai/risk-check/", api.RiskCheck.as_view()), path("api/", include(r.urls))]
