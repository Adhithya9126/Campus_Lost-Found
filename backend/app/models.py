from datetime import datetime, timezone
from . import db

def utcnow():
    return datetime.now(timezone.utc)

class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(180), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), default="USER", nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow)

    items = db.relationship("Item", backref="reporter", lazy=True)
    claims = db.relationship("Claim", backref="claimant", lazy=True)

class Item(db.Model):
    __tablename__ = "items"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    item_type = db.Column(db.String(10), nullable=False)  # LOST / FOUND
    item_name = db.Column(db.String(160), nullable=False)
    category = db.Column(db.String(80), nullable=False)
    description = db.Column(db.Text, nullable=False)
    location = db.Column(db.String(160), nullable=False)
    event_date = db.Column(db.Date, nullable=False)
    event_time = db.Column(db.String(20))
    identifying_features = db.Column(db.Text)
    image_filename = db.Column(db.String(255))
    status = db.Column(db.String(20), default="ACTIVE", nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow)

    claims = db.relationship("Claim", backref="item", lazy=True, cascade="all, delete-orphan")
    messages = db.relationship("Message", backref="item", lazy=True, cascade="all, delete-orphan")

class Claim(db.Model):
    __tablename__ = "claims"

    id = db.Column(db.Integer, primary_key=True)
    item_id = db.Column(db.Integer, db.ForeignKey("items.id"), nullable=False)
    claimant_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    verification_answer = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), default="PENDING", nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow)

class Message(db.Model):
    __tablename__ = "messages"

    id = db.Column(db.Integer, primary_key=True)
    sender_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    receiver_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    item_id = db.Column(db.Integer, db.ForeignKey("items.id"), nullable=False)
    message = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow)

    sender = db.relationship("User", foreign_keys=[sender_id])
    receiver = db.relationship("User", foreign_keys=[receiver_id])

def reject_pending_claims(item_id, exclude_claim_id=None):
    """Mark remaining pending claims for an item as rejected."""
    query = Claim.query.filter(Claim.item_id == item_id, Claim.status == "PENDING")
    if exclude_claim_id is not None:
        query = query.filter(Claim.id != exclude_claim_id)
    query.update({"status": "REJECTED"})
