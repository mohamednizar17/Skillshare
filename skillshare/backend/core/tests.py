from rest_framework.test import APITestCase

class Flow(APITestCase):
    def login(self, name):
        data = {"username": name, "password": "Str0ng!pass9"}
        self.assertEqual(self.client.post("/api/register/", data).status_code, 201)
        return "Token " + self.client.post("/api/login/", data).data["token"]

    def test_exchange(self):
        a, b = self.login("asha"), self.login("ravi")
        def call(token, method, url, data=None):
            self.client.credentials(HTTP_AUTHORIZATION=token)
            return getattr(self.client, method)(url, data)
        skill = call(a, "post", "/api/skills/", {"title": "Guitar", "category": "Music", "level": "Expert", "description": "Chords"}).data["id"]
        self.assertEqual(len(call(b, "get", "/api/skills/?q=guit").data), 1)
        self.assertEqual(call(b, "delete", f"/api/skills/{skill}/").status_code, 403)
        self.assertEqual(call(a, "post", "/api/requests/", {"skill": skill, "note": "hi"}).status_code, 400)
        rid = call(b, "post", "/api/requests/", {"skill": skill, "note": "hi"}).data["id"]
        self.assertEqual(call(b, "patch", f"/api/requests/{rid}/", {"status": "accepted"}).status_code, 403)
        self.assertEqual(call(a, "patch", f"/api/requests/{rid}/", {"status": "accepted"}).status_code, 200)
        uid = call(a, "get", "/api/me/").data["user"]
        self.assertEqual(call(b, "post", "/api/messages/", {"receiver": uid, "body": "Thanks"}).status_code, 201)
        self.assertEqual(call(b, "get", "/api/stats/").status_code, 403)
