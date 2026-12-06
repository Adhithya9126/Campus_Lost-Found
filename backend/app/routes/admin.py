from functools import wraps
from flask import Blueprint, render_template, session, redirect, url_for, flash, request
from .. import db
from ..models import User, Item, Claim

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")

def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if session.get("role") != "ADMIN":
            return "Forbidden", 403
        return fn(*args, **kwargs)
    return wrapper

@admin_bp.get("/")
@admin_required
def dashboard():
    stats = {
        "users": User.query.count(),
        "lost": Item.query.filter_by(item_type="LOST").count(),
        "found": Item.query.filter_by(item_type="FOUND").count(),
        "active": Item.query.filter_by(status="ACTIVE").count(),
        "returned": Item.query.filter_by(status="RETURNED").count(),
        "claims": Claim.query.count()
    }
    items = Item.query.order_by(Item.created_at.desc()).limit(30).all()
    claims = Claim.query.filter_by(status="PENDING").order_by(Claim.created_at.asc()).all()
    return render_template("admin.html", stats=stats, items=items, claims=claims)

@admin_bp.post("/items/<int:item_id>/status")
@admin_required
def status(item_id):
    item = db.get_or_404(Item, item_id)
    value = request.form.get("status", "").upper()
    if value not in {"ACTIVE", "CLAIMED", "RETURNED", "CLOSED"}:
        return "Invalid status", 400
    item.status = value
    db.session.commit()
    flash("Admin status update completed.", "success")
    return redirect(url_for("admin.dashboard"))

@admin_bp.post("/claims/<int:claim_id>")
@admin_required
def claim_action(claim_id):
    claim = db.get_or_404(Claim, claim_id)
    if claim.status != "PENDING":
        flash("This claim has already been reviewed.", "error")
        return redirect(url_for("admin.dashboard"))
    action = request.form.get("action", "").upper()
    if action not in {"APPROVED", "REJECTED"}:
        return "Invalid action", 400

    if action == "APPROVED":
        if claim.item.status != "ACTIVE":
            flash("This item is no longer available for claims.", "error")
            return redirect(url_for("admin.dashboard"))
    claim.status = action
    if action == "APPROVED":
        claim.item.status = "CLAIMED"
        Claim.query.filter(
            Claim.item_id == claim.item_id,
            Claim.id != claim.id,
            Claim.status == "PENDING",
        ).update({"status": "REJECTED"})
    db.session.commit()
    flash("Claim updated.", "success")
    return redirect(url_for("admin.dashboard"))
