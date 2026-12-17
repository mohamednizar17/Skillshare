from django.contrib import admin
from django.urls import path, include
from rest_framework.authtoken.views import obtain_auth_token
from rest_framework.routers import DefaultRouter
from core import api
r = DefaultRouter()
for name, view in [("skills", api.Skills), ("requests", api.Requests), ("messages", api.Messages)]:
    r.register(name, view, basename=name)
urlpatterns = [path("admin/", admin.site.urls), path("api/register/", api.RegisterView.as_view()), path("api/login/", obtain_auth_token), path("api/me/", api.MeView.as_view()), path("api/stats/", api.Stats.as_view()), path("api/", include(r.urls))]
