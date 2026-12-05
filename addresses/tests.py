from django.contrib.auth.models import User
from rest_framework.test import APITestCase

DATA = {"building": "B1", "locality": "L", "state": "S", "country": "C", "postal_code": "12345"}


class AddressAPITests(APITestCase):
    def setUp(self):
        self.u1 = User.objects.create_user("u1", password="x")
        self.u2 = User.objects.create_user("u2", password="x")
        self.client.force_authenticate(self.u1)

    def test_requires_auth(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get("/api/addresses/").status_code, 401)

    def test_first_is_default_and_user_from_request(self):
        r = self.client.post("/api/addresses/", {**DATA, "user": self.u2.id}, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertTrue(r.data["is_default"])
        self.assertEqual(self.u1.addresses.count(), 1)
        self.assertEqual(self.u2.addresses.count(), 0)

    def test_only_one_default(self):
        a = self.client.post("/api/addresses/", DATA, format="json").data
        b = self.client.post("/api/addresses/", {**DATA, "is_default": True}, format="json").data
        self.assertEqual(self.u1.addresses.filter(is_default=True).count(), 1)
        self.assertTrue(self.u1.addresses.get(pk=b["id"]).is_default)
        self.client.post(f"/api/addresses/{a['id']}/set-default/")
        self.assertTrue(self.u1.addresses.get(pk=a["id"]).is_default)
        self.assertEqual(self.u1.addresses.filter(is_default=True).count(), 1)

    def test_cannot_touch_others(self):
        a = self.client.post("/api/addresses/", DATA, format="json").data
        self.client.force_authenticate(self.u2)
        self.assertEqual(self.client.get(f"/api/addresses/{a['id']}/").status_code, 404)
        self.assertEqual(self.client.delete(f"/api/addresses/{a['id']}/").status_code, 404)
        self.assertEqual(self.client.get("/api/addresses/").data, [])

    def test_delete_default_promotes_another(self):
        a = self.client.post("/api/addresses/", DATA, format="json").data
        b = self.client.post("/api/addresses/", DATA, format="json").data
        self.assertEqual(self.client.delete(f"/api/addresses/{a['id']}/").status_code, 204)
        self.assertTrue(self.u1.addresses.get(pk=b["id"]).is_default)

    def test_patch(self):
        a = self.client.post("/api/addresses/", DATA, format="json").data
        r = self.client.patch(f"/api/addresses/{a['id']}/", {"state": "New"}, format="json")
        self.assertEqual(r.data["state"], "New")
        r = self.client.patch(f"/api/addresses/{a['id']}/", {"is_default": False}, format="json")
        self.assertEqual(r.status_code, 400)
