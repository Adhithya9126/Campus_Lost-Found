import io
import os
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
from sqlalchemy.exc import SQLAlchemyError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_app, db
from app.models import Claim, Item, Message, User


class AppTestCase(unittest.TestCase):
    def setUp(self):
        self.upload_dir = tempfile.TemporaryDirectory()
        self.app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "test-secret",
                "SQLALCHEMY_DATABASE_URI": "sqlite://",
                "WTF_CSRF_ENABLED": False,
                "UPLOAD_FOLDER": self.upload_dir.name,
            }
        )
        self.client = self.app.test_client()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()
        self.upload_dir.cleanup()

    def add_user(self, email, role="USER"):
        user = User(name=email, email=email, password_hash="unused", role=role)
        db.session.add(user)
        db.session.commit()
        return user

    def add_item(self, user_id, name="Lost keys"):
        item = Item(
            user_id=user_id,
            item_type="LOST",
            item_name=name,
            category="Keys",
            description="A set of keys",
            location="Library",
            event_date=date.today(),
        )
        db.session.add(item)
        db.session.commit()
        return item

    def test_application_requires_a_secret_key(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "SECRET_KEY"):
                create_app()

    def test_csrf_rejects_post_without_token(self):
        app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "test-secret",
                "SQLALCHEMY_DATABASE_URI": "sqlite://",
                "WTF_CSRF_ENABLED": True,
                "UPLOAD_FOLDER": self.upload_dir.name,
            }
        )
        response = app.test_client().post("/login", data={"email": "a@b.c"})
        self.assertEqual(response.status_code, 400)

    def test_admin_approval_rejects_other_pending_claims(self):
        with self.app.app_context():
            owner = self.add_user("owner@example.test")
            first_claimant = self.add_user("first@example.test")
            second_claimant = self.add_user("second@example.test")
            item = self.add_item(owner.id)
            first = Claim(item_id=item.id, claimant_id=first_claimant.id, verification_answer="Blue keychain")
            second = Claim(item_id=item.id, claimant_id=second_claimant.id, verification_answer="Small scratch")
            db.session.add_all([first, second])
            db.session.commit()
            item_id, claim_id, other_claim_id = item.id, first.id, second.id

        with self.client.session_transaction() as browser_session:
            browser_session["user_id"] = 99
            browser_session["role"] = "ADMIN"

        response = self.client.post(
            f"/admin/claims/{claim_id}",
            data={"action": "APPROVED"},
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        with self.app.app_context():
            self.assertEqual(db.session.get(Item, item_id).status, "CLAIMED")
            self.assertEqual(db.session.get(Claim, claim_id).status, "APPROVED")
            self.assertEqual(db.session.get(Claim, other_claim_id).status, "REJECTED")

    def test_item_messages_are_only_visible_to_conversation_participants(self):
        with self.app.app_context():
            owner = self.add_user("owner@example.test")
            sender = self.add_user("sender@example.test")
            visitor = self.add_user("visitor@example.test")
            item = self.add_item(owner.id)
            item_id, owner_id, sender_id, visitor_id = item.id, owner.id, sender.id, visitor.id

        with self.client.session_transaction() as browser_session:
            browser_session["user_id"] = sender_id
            browser_session["role"] = "USER"
        response = self.client.post(
            f"/items/{item_id}/message",
            data={"message": "I found a matching keychain"},
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"I found a matching keychain", response.data)

        with self.client.session_transaction() as browser_session:
            browser_session["user_id"] = owner_id
            browser_session["role"] = "USER"
        response = self.client.post(
            f"/items/{item_id}/message",
            data={"receiver_id": str(sender_id), "message": "Please describe the keychain"},
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)

        with self.client.session_transaction() as browser_session:
            browser_session["user_id"] = sender_id
            browser_session["role"] = "USER"
        response = self.client.get(f"/items/{item_id}")
        self.assertIn(b"Please describe the keychain", response.data)

        with self.client.session_transaction() as browser_session:
            browser_session["user_id"] = visitor_id
            browser_session["role"] = "USER"
        response = self.client.get(f"/items/{item_id}")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn(b"I found a matching keychain", response.data)
        self.assertNotIn(b"Please describe the keychain", response.data)
        with self.app.app_context():
            self.assertEqual(Message.query.count(), 2)

    def test_owner_does_not_see_claim_form_when_replying_to_messages(self):
        with self.app.app_context():
            owner = self.add_user("owner@example.test")
            sender = self.add_user("sender@example.test")
            item = self.add_item(owner.id)
            db.session.add(Message(sender_id=sender.id, receiver_id=owner.id, item_id=item.id, message="Found it"))
            db.session.commit()
            item_id, owner_id, sender_id = item.id, owner.id, sender.id

        with self.client.session_transaction() as browser_session:
            browser_session["user_id"] = owner_id
            browser_session["role"] = "USER"
        owner_page = self.client.get(f"/items/{item_id}")
        self.assertEqual(owner_page.status_code, 200)
        self.assertIn(b"Reply to a Message", owner_page.data)
        self.assertNotIn(b"Claim Item", owner_page.data)

        with self.client.session_transaction() as browser_session:
            browser_session["user_id"] = sender_id
            browser_session["role"] = "USER"
        sender_page = self.client.get(f"/items/{item_id}")
        self.assertEqual(sender_page.status_code, 200)
        self.assertIn(b"Claim Item", sender_page.data)

    def test_owner_can_edit_report_and_non_owner_is_forbidden(self):
        with self.app.app_context():
            owner = self.add_user("owner@example.test")
            other = self.add_user("other@example.test")
            item = self.add_item(owner.id, name="Blue Bottle")
            item_id, owner_id, other_id = item.id, owner.id, other.id

        with self.client.session_transaction() as browser_session:
            browser_session["user_id"] = other_id
            browser_session["role"] = "USER"
        forbidden = self.client.post(
            f"/items/{item_id}/edit",
            data={
                "item_name": "Hacked",
                "category": "Other",
                "description": "Updated",
                "location": "Gym",
                "event_date": "2026-01-10",
            },
        )
        self.assertEqual(forbidden.status_code, 403)

        with self.client.session_transaction() as browser_session:
            browser_session["user_id"] = owner_id
            browser_session["role"] = "USER"
        updated = self.client.post(
            f"/items/{item_id}/edit",
            data={
                "item_name": "Blue Hydroflask",
                "category": "Personal",
                "description": "Insulated bottle with sticker",
                "location": "Science Hall",
                "event_date": "2026-01-10",
            },
            follow_redirects=True,
        )
        self.assertEqual(updated.status_code, 200)
        with self.app.app_context():
            refreshed = db.session.get(Item, item_id)
            self.assertEqual(refreshed.item_name, "Blue Hydroflask")
            self.assertEqual(refreshed.location, "Science Hall")

    def test_invalid_image_signature_is_rejected(self):
        with self.app.app_context():
            owner = self.add_user("owner@example.test")
            owner_id = owner.id

        with self.client.session_transaction() as browser_session:
            browser_session["user_id"] = owner_id
            browser_session["role"] = "USER"

        fake_png = (io.BytesIO(b"not-actually-a-png"), "shell.png")
        bad_response = self.client.post(
            "/items/new/lost",
            data={
                "item_name": "Silver Laptop",
                "category": "Electronics",
                "description": "14 inch laptop",
                "location": "Cafeteria",
                "event_date": "2026-01-12",
                "image": fake_png,
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(bad_response.status_code, 200)
        self.assertIn(b"Unsupported or invalid image file", bad_response.data)
        self.assertIn(b"Silver Laptop", bad_response.data)
        self.assertEqual(os.listdir(self.upload_dir.name), [])
        with self.app.app_context():
            self.assertEqual(Item.query.count(), 0)

        valid_png = (io.BytesIO(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"), "photo.png")
        good_response = self.client.post(
            "/items/new/lost",
            data={
                "item_name": "Silver Laptop",
                "category": "Electronics",
                "description": "14 inch laptop",
                "location": "Cafeteria",
                "event_date": "2026-01-12",
                "image": valid_png,
            },
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        self.assertEqual(good_response.status_code, 200)
        self.assertEqual(len(os.listdir(self.upload_dir.name)), 1)

    def test_browse_supports_status_and_all_filtering(self):
        with self.app.app_context():
            owner = self.add_user("owner@example.test")
            active_item = self.add_item(owner.id, name="Active Wallet")
            claimed_item = Item(
                user_id=owner.id,
                item_type="FOUND",
                item_name="Claimed Umbrella",
                category="Personal",
                description="Black umbrella",
                location="Main Gate",
                event_date=date.today(),
                status="CLAIMED",
            )
            db.session.add(claimed_item)
            db.session.commit()
            owner_id = owner.id

        with self.client.session_transaction() as browser_session:
            browser_session["user_id"] = owner_id
            browser_session["role"] = "USER"

        default_view = self.client.get("/items/")
        self.assertEqual(default_view.status_code, 200)
        self.assertIn(b"Active Wallet", default_view.data)
        self.assertNotIn(b"Claimed Umbrella", default_view.data)

        claimed_view = self.client.get("/items/?status=CLAIMED")
        self.assertEqual(claimed_view.status_code, 200)
        self.assertIn(b"Claimed Umbrella", claimed_view.data)
        self.assertNotIn(b"Active Wallet", claimed_view.data)

        all_view = self.client.get("/items/?status=ALL")
        self.assertEqual(all_view.status_code, 200)
        self.assertIn(b"Active Wallet", all_view.data)
        self.assertIn(b"Claimed Umbrella", all_view.data)

    def test_dashboard_displays_actual_item_counts(self):
        with self.app.app_context():
            owner = self.add_user("owner@example.test")
            db.session.add_all([
                Item(
                    user_id=owner.id,
                    item_type="LOST",
                    item_name="Lost Watch",
                    category="Accessories",
                    description="Silver watch",
                    location="Lab",
                    event_date=date.today(),
                    status="ACTIVE",
                ),
                Item(
                    user_id=owner.id,
                    item_type="FOUND",
                    item_name="Found ID",
                    category="Documents",
                    description="Student card",
                    location="Library",
                    event_date=date.today(),
                    status="ACTIVE",
                ),
                Item(
                    user_id=owner.id,
                    item_type="FOUND",
                    item_name="Returned Charger",
                    category="Electronics",
                    description="USB-C charger",
                    location="Auditorium",
                    event_date=date.today(),
                    status="RETURNED",
                ),
            ])
            db.session.commit()
            owner_id = owner.id

        with self.client.session_transaction() as browser_session:
            browser_session["user_id"] = owner_id
            browser_session["user_name"] = "Owner"
            browser_session["role"] = "USER"

        page = self.client.get("/")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"<span>Active Lost</span><strong>1</strong>", page.data)
        self.assertIn(b"<span>Active Found</span><strong>1</strong>", page.data)
        self.assertIn(b"<span>Items Returned</span><strong>1</strong>", page.data)

    def test_health_endpoint_checks_database_connectivity(self):
        ok_response = self.client.get("/health")
        self.assertEqual(ok_response.status_code, 200)
        self.assertEqual(
            ok_response.get_json(),
            {"status": "ok", "service": "campus-lost-found", "database": "connected"},
        )

        with patch("app.routes.main.db.session.execute", side_effect=SQLAlchemyError("db down")):
            degraded_response = self.client.get("/health")
        self.assertEqual(degraded_response.status_code, 503)
        self.assertEqual(
            degraded_response.get_json(),
            {"status": "degraded", "service": "campus-lost-found", "database": "unavailable"},
        )

    def test_owner_can_delete_report_and_image_while_non_owner_is_forbidden(self):
        with self.app.app_context():
            owner = self.add_user("owner@example.test")
            other = self.add_user("other@example.test")
            owner_id, other_id = owner.id, other.id

        with self.client.session_transaction() as browser_session:
            browser_session["user_id"] = owner_id
            browser_session["role"] = "USER"

        valid_png = (io.BytesIO(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"), "bag.png")
        self.client.post(
            "/items/new/lost",
            data={
                "item_name": "Canvas Backpack",
                "category": "Personal",
                "description": "Grey backpack",
                "location": "Hostel",
                "event_date": "2026-01-15",
                "image": valid_png,
            },
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        with self.app.app_context():
            item = Item.query.first()
            item_id = item.id
            self.assertEqual(len(os.listdir(self.upload_dir.name)), 1)

        with self.client.session_transaction() as browser_session:
            browser_session["user_id"] = other_id
            browser_session["role"] = "USER"
        forbidden = self.client.post(f"/items/{item_id}/delete")
        self.assertEqual(forbidden.status_code, 403)

        with self.client.session_transaction() as browser_session:
            browser_session["user_id"] = owner_id
            browser_session["role"] = "USER"
        deleted = self.client.post(f"/items/{item_id}/delete", follow_redirects=True)
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(os.listdir(self.upload_dir.name), [])
        with self.app.app_context():
            self.assertIsNone(db.session.get(Item, item_id))

    def test_claimant_can_withdraw_pending_claim_only(self):
        with self.app.app_context():
            owner = self.add_user("owner@example.test")
            claimant = self.add_user("claimant@example.test")
            other = self.add_user("other@example.test")
            item = self.add_item(owner.id)
            pending = Claim(item_id=item.id, claimant_id=claimant.id, verification_answer="Serial 123")
            approved = Claim(item_id=item.id, claimant_id=claimant.id, verification_answer="Serial 456", status="APPROVED")
            db.session.add_all([pending, approved])
            db.session.commit()
            item_id, pending_id, approved_id = item.id, pending.id, approved.id
            claimant_id, other_id = claimant.id, other.id

        with self.client.session_transaction() as browser_session:
            browser_session["user_id"] = other_id
            browser_session["role"] = "USER"
        forbidden = self.client.post(f"/items/{item_id}/claims/{pending_id}/withdraw")
        self.assertEqual(forbidden.status_code, 403)

        with self.client.session_transaction() as browser_session:
            browser_session["user_id"] = claimant_id
            browser_session["role"] = "USER"
        mine_page = self.client.get("/items/mine/reports")
        self.assertEqual(mine_page.status_code, 200)
        self.assertIn(f"/items/{item_id}".encode(), mine_page.data)

        withdrawn = self.client.post(f"/items/{item_id}/claims/{pending_id}/withdraw", follow_redirects=True)
        self.assertEqual(withdrawn.status_code, 200)
        self.assertIn(b"Pending claim withdrawn", withdrawn.data)

        blocked = self.client.post(f"/items/{item_id}/claims/{approved_id}/withdraw", follow_redirects=True)
        self.assertEqual(blocked.status_code, 200)
        self.assertIn(b"Only pending claims can be withdrawn", blocked.data)
        with self.app.app_context():
            self.assertIsNone(db.session.get(Claim, pending_id))
            self.assertIsNotNone(db.session.get(Claim, approved_id))

    def test_auth_redirects_logged_in_users_and_preserves_register_fields(self):
        invalid = self.client.post(
            "/register",
            data={
                "name": "Alex Student",
                "email": "not-an-email",
                "password": "secret123",
                "confirm_password": "secret123",
            },
        )
        self.assertEqual(invalid.status_code, 200)
        self.assertIn(b"Please enter a valid email address", invalid.data)
        self.assertIn(b'value="Alex Student"', invalid.data)
        self.assertIn(b'value="not-an-email"', invalid.data)

        with self.client.session_transaction() as browser_session:
            browser_session["user_id"] = 1
            browser_session["role"] = "USER"
        self.assertEqual(self.client.get("/login").status_code, 302)
        self.assertEqual(self.client.get("/register").status_code, 302)

    def test_admin_requires_login_and_closing_item_rejects_pending_claims(self):
        anon = self.client.get("/admin/")
        self.assertEqual(anon.status_code, 302)
        self.assertIn("/login", anon.headers["Location"])

        with self.app.app_context():
            owner = self.add_user("owner@example.test")
            claimant = self.add_user("claimant@example.test")
            item = self.add_item(owner.id)
            claim = Claim(item_id=item.id, claimant_id=claimant.id, verification_answer="Black strap")
            db.session.add(claim)
            db.session.commit()
            item_id, claim_id, owner_id = item.id, claim.id, owner.id

        with self.client.session_transaction() as browser_session:
            browser_session["user_id"] = owner_id
            browser_session["role"] = "USER"
        self.assertEqual(self.client.get("/admin/").status_code, 403)

        self.client.post(
            f"/items/{item_id}/status",
            data={"status": "RETURNED"},
            follow_redirects=True,
        )
        with self.app.app_context():
            self.assertEqual(db.session.get(Item, item_id).status, "RETURNED")
            self.assertEqual(db.session.get(Claim, claim_id).status, "REJECTED")


if __name__ == "__main__":
    unittest.main()
