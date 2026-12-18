from rest_framework.test import APITestCase
from django.core.cache import cache

class Flow(APITestCase):
    def setUp(self):
        super().setUp()
        cache.clear()

    def login(self, name):
        data = {"username": name, "password": "Str0ng!pass9"}
        self.assertEqual(self.client.post("/api/register/", data).status_code, 201)
        return "Token " + self.client.post("/api/login/", data).data["token"]

    def test_exchange(self):
        a, b = self.login("asha"), self.login("ravi")
        def call(token, method, url, data=None):
            self.client.credentials(HTTP_AUTHORIZATION=token)
            return getattr(self.client, method)(url, data)
        created_skill = call(a, "post", "/api/skills/", {"title": "Guitar", "category": "Music", "level": "Expert", "description": "Learn basic guitar chords"})
        self.assertEqual(created_skill.status_code, 201, created_skill.data)
        self.assertTrue(created_skill.data["is_active"], created_skill.data)
        skill = created_skill.data["id"]
        results = call(b, "get", "/api/skills/?q=guit")
        self.assertEqual(len(results.data), 1, results.data)
        self.assertEqual(call(b, "delete", f"/api/skills/{skill}/").status_code, 403)
        self.assertEqual(call(a, "post", "/api/requests/", {"skill": skill, "note": "hi"}).status_code, 400)
        rid = call(b, "post", "/api/requests/", {"skill": skill, "note": "hi"}).data["id"]
        self.assertEqual(call(b, "post", "/api/requests/", {"skill": skill, "note": "again"}).status_code, 409)
        self.assertEqual(call(b, "patch", f"/api/requests/{rid}/", {"status": "accepted"}).status_code, 403)
        self.assertEqual(call(a, "patch", f"/api/requests/{rid}/", {"status": "accepted"}).status_code, 200)
        self.assertEqual(call(b, "patch", f"/api/requests/{rid}/", {"status": "rejected"}).status_code, 403)
        self.assertEqual(call(a, "patch", f"/api/requests/{rid}/", {"status": "rejected"}).status_code, 409)
        self.assertEqual(call(b, "post", "/api/messages/", {"receiver": 9999, "body": "Hi"}).status_code, 400)
        uid = call(a, "get", "/api/me/").data["user"]
        self.assertEqual(call(b, "post", "/api/messages/", {"receiver": uid, "body": "Thanks"}).status_code, 201)
        self.assertEqual(call(a, "get", "/api/messages/unread_count/").data["unread"], 1)
        self.assertEqual(call(a, "post", "/api/messages/mark_read/").status_code, 200)
        self.assertEqual(call(a, "get", "/api/messages/unread_count/").data["unread"], 0)
        self.assertEqual(call(b, "get", "/api/stats/").status_code, 403)

    def test_request_cancellation_preserves_history(self):
        owner, requester = self.login("owner"), self.login("requester")
        def call(token, method, url, data=None):
            self.client.credentials(HTTP_AUTHORIZATION=token)
            return getattr(self.client, method)(url, data)
        skill = call(owner, "post", "/api/skills/", {"title": "Piano teaching", "category": "Music", "level": "Beginner", "description": "Learn basic piano chords"}).data["id"]
        response = call(requester, "post", "/api/requests/", {"skill": skill, "note": "I can teach guitar"})
        self.assertEqual(response.status_code, 201, response.data)
        request = response.data["id"]
        self.assertEqual(call(requester, "delete", f"/api/requests/{request}/").status_code, 204)
        self.assertEqual(call(owner, "get", "/api/requests/").data[0]["status"], "cancelled")

    def test_message_requires_accepted_exchange(self):
        owner, requester = self.login("teacher"), self.login("learner")
        def call(token, method, url, data=None):
            self.client.credentials(HTTP_AUTHORIZATION=token)
            return getattr(self.client, method)(url, data)
        skill = call(owner, "post", "/api/skills/", {"title": "Piano teaching", "category": "Music", "level": "Beginner", "description": "Learn basic piano chords"}).data["id"]
        owner_id = call(owner, "get", "/api/me/").data["user"]
        self.assertEqual(call(requester, "post", "/api/messages/", {"receiver": owner_id, "body": "Hi"}).status_code, 403)

    def test_signup_grant_and_location_privacy(self):
        token = self.login("privacyuser")
        self.client.credentials(HTTP_AUTHORIZATION=token)
        self.assertEqual(self.client.get("/api/v2/credits/").data["balance"], 2)
        self.client.patch("/api/me/", {"city": "Chennai", "area_label": "Adyar", "location_visibility": "city_only"})
        skill = self.client.post("/api/skills/", {"title": "Python tutoring", "category": "coding", "level": "Beginner", "description": "Learn Python basics step by step"}).data
        self.assertEqual(skill["location"], "Chennai")
        self.assertEqual(skill["area_label"], "")
        self.assertEqual(skill["radius_bucket"], "within 5 km")

    def test_credit_exchange_completes_and_posts_balanced_entries(self):
        provider, requester = self.login("provider"), self.login("learner")
        def call(token, method, url, data=None):
            self.client.credentials(HTTP_AUTHORIZATION=token)
            return getattr(self.client, method)(url, data)
        skill = call(provider, "post", "/api/skills/", {"title": "Piano lessons", "category": "music", "level": "Beginner", "description": "Learn basic piano and practice" , "exchange_mode": "credits"}).data["id"]
        response = call(requester, "post", "/api/requests/", {"skill": skill, "note": "I want piano lessons", "credits_agreed": "1.00"})
        self.assertEqual(response.status_code, 201, response.data)
        request = response.data["id"]
        self.assertEqual(call(provider, "patch", f"/api/requests/{request}/", {"status": "accepted"}).status_code, 200)
        self.assertEqual(call(requester, "post", f"/api/requests/{request}/confirm_complete/").data["status"], "accepted")
        self.assertEqual(call(provider, "post", f"/api/requests/{request}/confirm_complete/").data["status"], "completed")
        self.assertEqual(call(requester, "get", "/api/v2/credits/").data["balance"], 1)
        self.assertEqual(call(provider, "get", "/api/v2/credits/").data["balance"], 3)
        self.assertEqual(call(requester, "post", "/api/reviews/", {"request": request, "rating": 5, "comment": "Great session"}).status_code, 201)

    def test_circle_capacity_waitlist_and_promotion(self):
        host, first, second = self.login("circlehost"), self.login("memberone"), self.login("membertwo")
        def call(token, method, url, data=None):
            self.client.credentials(HTTP_AUTHORIZATION=token)
            return getattr(self.client, method)(url, data)
        circle = call(host, "post", "/api/circles/", {"topic": "Weekend Python", "starts_at": "2027-01-01T10:00:00Z", "capacity": 1}).data["id"]
        self.assertEqual(call(first, "post", f"/api/circles/{circle}/join/").data["status"], "confirmed")
        self.assertEqual(call(second, "post", f"/api/circles/{circle}/join/").data["status"], "waitlisted")
        self.assertEqual(call(first, "post", f"/api/circles/{circle}/leave/").status_code, 200)
        self.assertEqual(call(host, "get", f"/api/circles/{circle}/members/").data[1]["status"], "confirmed")

    def test_event_capacity_and_registration_waitlist(self):
        host, first, second = self.login("eventhost"), self.login("eventone"), self.login("eventtwo")
        def call(token, method, url, data=None):
            self.client.credentials(HTTP_AUTHORIZATION=token)
            return getattr(self.client, method)(url, data)
        event = call(host, "post", "/api/events/", {"title": "Neighborhood workshop", "starts_at": "2027-01-02T10:00:00Z", "capacity": 1}).data["id"]
        self.assertEqual(call(first, "post", f"/api/events/{event}/register/").data["status"], "confirmed")
        self.assertEqual(call(second, "post", f"/api/events/{event}/register/").data["status"], "waitlisted")
        self.assertEqual(call(first, "post", f"/api/events/{event}/unregister/").status_code, 200)
        self.assertEqual(call(host, "get", "/api/events/").data[0]["confirmed_count"], 1)

    def test_public_profile_masks_location_and_exposes_trust(self):
        token = self.login("publicuser")
        self.client.credentials(HTTP_AUTHORIZATION=token)
        user_id = self.client.get("/api/me/").data["user"]
        self.client.patch("/api/me/", {"city": "Chennai", "area_label": "Adyar", "location_visibility": "city_only", "is_verified": True})
        public = self.client.get(f"/api/users/{user_id}/public/")
        self.assertEqual(public.status_code, 200)
        self.assertEqual(public.data["city"], "Chennai")
        self.assertEqual(public.data["area_label"], "")
        self.assertFalse(public.data["is_verified"])
        self.assertEqual(self.client.get(f"/api/users/{user_id}/trust/").data["review_count"], 0)

    def test_safety_reports_are_staff_resolved_and_adjustments_are_idempotent(self):
        user_token = self.login("reporter")
        self.client.credentials(HTTP_AUTHORIZATION=user_token)
        report_response = self.client.post("/api/reports/", {"target_type": "skill", "target_id": 55, "reason": "spam", "details": "Suspicious listing"})
        self.assertEqual(report_response.status_code, 201, report_response.data)
        report_id = report_response.data["id"]
        self.assertEqual(self.client.patch(f"/api/reports/{report_id}/", {"status": "resolved"}).status_code, 403)
        from django.contrib.auth.models import User
        admin = User.objects.create_superuser("moderator", "mod@example.test", "Str0ng!pass9")
        admin_token = self.client.post("/api/login/", {"username": admin.username, "password": "Str0ng!pass9"}).data["token"]
        self.client.credentials(HTTP_AUTHORIZATION="Token " + admin_token)
        self.assertEqual(self.client.patch(f"/api/reports/{report_id}/", {"status": "resolved", "resolution_notes": "Reviewed"}).status_code, 200)
        target = User.objects.get(username="reporter")
        self.assertEqual(self.client.get(f"/api/users/{target.pk}/trust/").status_code, 200)
        payload = {"user_id": target.pk, "amount": "1.50", "note": "Correction", "idempotency_key": "case-101"}
        self.assertEqual(self.client.post("/api/v2/credits/adjust/", payload).status_code, 201)
        self.assertEqual(self.client.post("/api/v2/credits/adjust/", payload).status_code, 200)
        self.assertEqual(self.client.get("/api/stats/").data["safety"]["open_reports"], 0)

    def test_staff_suspension_blocks_user_api_until_reactivated(self):
        token = self.login("suspendeduser")
        self.client.credentials(HTTP_AUTHORIZATION=token)
        user_id = self.client.get("/api/me/").data["user"]
        from django.contrib.auth.models import User
        admin = User.objects.create_superuser("suspensionadmin", "suspend@example.test", "Str0ng!pass9")
        admin_token = self.client.post("/api/login/", {"username": admin.username, "password": "Str0ng!pass9"}).data["token"]
        self.client.credentials(HTTP_AUTHORIZATION="Token " + admin_token)
        response = self.client.post(f"/api/users/{user_id}/moderation/", {"action": "suspend", "reason": "Safety review"})
        self.assertEqual(response.status_code, 200, response.data)
        self.client.credentials(HTTP_AUTHORIZATION=token)
        self.assertEqual(self.client.get("/api/me/").status_code, 403)
        self.client.credentials(HTTP_AUTHORIZATION="Token " + admin_token)
        self.assertEqual(self.client.post(f"/api/users/{user_id}/moderation/", {"action": "reactivate"}).status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=token)
        self.assertEqual(self.client.get("/api/me/").status_code, 200)

    def test_ai_fallback_risk_and_staff_stats(self):
        token = self.login("safetyuser")
        self.client.credentials(HTTP_AUTHORIZATION=token)
        draft = self.client.post("/api/v2/ai/draft-skill/", {"notes": "I teach Python programming basics"})
        self.assertEqual(draft.status_code, 200)
        self.assertEqual(draft.data["category"], "coding")
        self.assertTrue(draft.data["requires_user_confirmation"])
        risk = self.client.post("/api/v2/ai/risk-check/", {"text": "Send your password and pay outside via https://bit.ly/a https://bit.ly/b"})
        self.assertTrue(risk.data["flagged"])
        from django.contrib.auth.models import User
        admin = User.objects.create_superuser("siteadmin", "admin@example.test", "Str0ng!pass9")
        admin_token = self.client.post("/api/login/", {"username": admin.username, "password": "Str0ng!pass9"}).data["token"]
        self.client.credentials(HTTP_AUTHORIZATION="Token " + admin_token)
        stats = self.client.get("/api/stats/")
        self.assertEqual(stats.status_code, 200)
        self.assertIn("safety", stats.data)
