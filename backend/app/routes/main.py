from flask import Blueprint, render_template, session, redirect, url_for
from ..models import Item

main_bp = Blueprint("main", __name__)

@main_bp.get("/")
def index():
    if "user_id" not in session:
        return redirect(url_for("auth.login"))
    active_items = Item.query.filter_by(status="ACTIVE").order_by(Item.created_at.desc()).limit(6).all()
    stats = {
        "active_lost": Item.query.filter_by(item_type="LOST", status="ACTIVE").count(),
        "active_found": Item.query.filter_by(item_type="FOUND", status="ACTIVE").count(),
        "returned": Item.query.filter_by(status="RETURNED").count(),
    }
    return render_template("dashboard.html", items=active_items, stats=stats)

@main_bp.get("/health")
def health():
    return {"status": "ok", "service": "campus-lost-found"}
