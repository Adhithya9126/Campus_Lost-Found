import os
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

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


if __name__ == "__main__":
    unittest.main()
