import os
import re
from datetime import datetime, timezone
from flask import Blueprint, render_template, request, redirect, url_for, flash, session, current_app
from werkzeug.utils import secure_filename
from .. import db
from ..models import User, Item, Claim, Message, reject_pending_claims

items_bp = Blueprint("items", __name__, url_prefix="/items")

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}
ITEM_CATEGORIES = (
    "Electronics",
    "Documents",
    "Personal",
    "Accessories",
    "Clothing",
    "Keys",
    "Books",
    "Other",
)
ITEM_STATUSES = ("ACTIVE", "CLAIMED", "RETURNED", "CLOSED")

def login_required():
    return "user_id" in session

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

def has_valid_image_signature(file):
    """Verify the uploaded stream begins with a supported image file signature."""
    stream = file.stream
    pos = stream.tell()
    header = stream.read(16)
    stream.seek(pos)
    return (
        header.startswith(b"\x89PNG\r\n\x1a\n")
        or header.startswith(b"\xff\xd8\xff")
        or header.startswith((b"GIF87a", b"GIF89a"))
        or (len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP")
    )

def save_image(file):
    if not file or not file.filename:
        return None
    if not allowed_file(file.filename) or not has_valid_image_signature(file):
        return None
    filename = secure_filename(file.filename)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S%f")
    filename = f"{stamp}_{filename}"
    path = os.path.join(current_app.config["UPLOAD_FOLDER"], filename)
    file.save(path)
    return filename

def delete_image_file(filename):
    """Remove an uploaded image file from the upload folder if it exists."""
    if not filename:
        return
    safe_name = os.path.basename(filename)
    path = os.path.join(current_app.config["UPLOAD_FOLDER"], safe_name)
    if os.path.isfile(path):
        os.remove(path)

def validate_item_submission(form, upload):
    """Validate report fields and optional image upload, returning parsed data or an error message."""
    name = form.get("item_name", "").strip()
    category = form.get("category", "").strip()
    description = form.get("description", "").strip()
    location = form.get("location", "").strip()
    date_text = form.get("event_date", "")
    time_text = form.get("event_time", "").strip()
    features = form.get("identifying_features", "").strip()

    if not all([name, category, description, location, date_text]):
        return None, "Please complete all required fields."

    try:
        event_date = datetime.strptime(date_text, "%Y-%m-%d").date()
    except ValueError:
        return None, "Invalid date."

    if upload and upload.filename:
        if not allowed_file(upload.filename) or not has_valid_image_signature(upload):
            return None, "Unsupported or invalid image file. Use PNG, JPG, GIF, or WEBP."

    return {
        "item_name": name,
        "category": category,
        "description": description,
        "location": location,
        "event_date": event_date,
        "event_time": time_text,
        "identifying_features": features,
    }, None

@items_bp.route("/new/<item_type>", methods=["GET", "POST"])
def new_item(item_type):
    if not login_required():
        return redirect(url_for("auth.login"))
    item_type = item_type.upper()
    if item_type not in {"LOST", "FOUND"}:
        return "Invalid item type", 400

    if request.method == "POST":
        upload = request.files.get("image")
        parsed, error = validate_item_submission(request.form, upload)
        if error:
            flash(error, "error")
            return render_template("item_form.html", item_type=item_type, item=None, form_data=request.form, categories=ITEM_CATEGORIES)

        filename = save_image(upload)
        item = Item(
            user_id=session["user_id"],
            item_type=item_type,
            image_filename=filename,
            **parsed,
        )
        db.session.add(item)
        db.session.commit()

        flash("Report submitted successfully.", "success")
        return redirect(url_for("items.detail", item_id=item.id))

    return render_template("item_form.html", item_type=item_type, item=None, form_data=None, categories=ITEM_CATEGORIES)

@items_bp.route("/<int:item_id>/edit", methods=["GET", "POST"])
def edit_item(item_id):
    if not login_required():
        return redirect(url_for("auth.login"))
    item = db.get_or_404(Item, item_id)
    if item.user_id != session["user_id"] and session.get("role") != "ADMIN":
        return "Forbidden", 403

    if request.method == "POST":
        upload = request.files.get("image")
        parsed, error = validate_item_submission(request.form, upload)
        if error:
            flash(error, "error")
            return render_template("item_form.html", item_type=item.item_type, item=item, form_data=request.form, categories=ITEM_CATEGORIES)

        for field, value in parsed.items():
            setattr(item, field, value)

        new_filename = save_image(upload)
        if new_filename:
            delete_image_file(item.image_filename)
            item.image_filename = new_filename

        db.session.commit()
        flash("Report updated successfully.", "success")
        return redirect(url_for("items.detail", item_id=item.id))

    return render_template("item_form.html", item_type=item.item_type, item=item, form_data=None, categories=ITEM_CATEGORIES)

@items_bp.get("/")
def browse():
    if not login_required():
        return redirect(url_for("auth.login"))

    q = request.args.get("q", "").strip()
    item_type = request.args.get("type", "").upper()
    category = request.args.get("category", "").strip()
    location = request.args.get("location", "").strip()
    status = request.args.get("status", "ACTIVE").upper()
    if status not in (*ITEM_STATUSES, "ALL"):
        status = "ACTIVE"

    query = Item.query
    if status != "ALL":
        query = query.filter_by(status=status)
    if item_type in {"LOST", "FOUND"}:
        query = query.filter_by(item_type=item_type)
    if category:
        query = query.filter(Item.category.ilike(f"%{category}%"))
    if location:
        query = query.filter(Item.location.ilike(f"%{location}%"))
    if q:
        like = f"%{q}%"
        query = query.filter(
            db.or_(
                Item.item_name.ilike(like),
                Item.description.ilike(like),
                Item.identifying_features.ilike(like),
                Item.category.ilike(like)
            )
        )

    items = query.order_by(Item.created_at.desc()).all()
    return render_template(
        "browse.html",
        items=items,
        q=q,
        item_type=item_type,
        category=category,
        location=location,
        status=status,
        categories=ITEM_CATEGORIES,
        statuses=ITEM_STATUSES,
    )

@items_bp.get("/<int:item_id>")
def detail(item_id):
    if not login_required():
        return redirect(url_for("auth.login"))
    item = db.get_or_404(Item, item_id)
    matches = possible_matches(item)
    messages = Message.query.filter_by(item_id=item.id).filter(
        db.or_(
            Message.sender_id == session["user_id"],
            Message.receiver_id == session["user_id"],
        )
    ).order_by(Message.created_at.asc()).all()
    conversation_users = []
    if item.user_id == session["user_id"]:
        participant_ids = Message.query.filter_by(
            item_id=item.id,
            receiver_id=session["user_id"],
        ).with_entities(Message.sender_id).distinct()
        conversation_users = User.query.filter(User.id.in_(participant_ids)).order_by(User.name).all()
    user_pending_claim = None
    if item.user_id != session["user_id"]:
        user_pending_claim = Claim.query.filter_by(
            item_id=item.id,
            claimant_id=session["user_id"],
            status="PENDING",
        ).first()
    return render_template(
        "item_detail.html",
        item=item,
        matches=matches,
        messages=messages,
        conversation_users=conversation_users,
        user_pending_claim=user_pending_claim,
    )

@items_bp.post("/<int:item_id>/claim")
def claim(item_id):
    if not login_required():
        return redirect(url_for("auth.login"))
    item = db.get_or_404(Item, item_id)

    if item.user_id == session["user_id"]:
        flash("You cannot claim your own report.", "error")
        return redirect(url_for("items.detail", item_id=item.id))

    if item.status != "ACTIVE":
        flash("This item is no longer available for claims.", "error")
        return redirect(url_for("items.detail", item_id=item.id))

    answer = request.form.get("verification_answer", "").strip()
    if not answer:
        flash("Please provide verification information.", "error")
        return redirect(url_for("items.detail", item_id=item.id))

    existing = Claim.query.filter_by(item_id=item.id, claimant_id=session["user_id"], status="PENDING").first()
    if existing:
        flash("You already have a pending claim.", "error")
        return redirect(url_for("items.detail", item_id=item.id))

    db.session.add(Claim(
        item_id=item.id,
        claimant_id=session["user_id"],
        verification_answer=answer
    ))
    db.session.commit()
    flash("Claim submitted. An administrator can review it.", "success")
    return redirect(url_for("items.detail", item_id=item.id))

@items_bp.post("/<int:item_id>/claims/<int:claim_id>/withdraw")
def withdraw_claim(item_id, claim_id):
    if not login_required():
        return redirect(url_for("auth.login"))
    claim = db.get_or_404(Claim, claim_id)
    if claim.item_id != item_id:
        return "Not found", 404
    if claim.claimant_id != session["user_id"]:
        return "Forbidden", 403
    if claim.status != "PENDING":
        flash("Only pending claims can be withdrawn.", "error")
        return redirect(url_for("items.mine"))

    db.session.delete(claim)
    db.session.commit()
    flash("Pending claim withdrawn.", "success")
    return redirect(url_for("items.mine"))

@items_bp.post("/<int:item_id>/message")
def message(item_id):
    if not login_required():
        return redirect(url_for("auth.login"))
    item = db.get_or_404(Item, item_id)
    body = request.form.get("message", "").strip()
    if not body:
        flash("Message cannot be empty.", "error")
        return redirect(url_for("items.detail", item_id=item.id))

    sender_id = session["user_id"]
    if item.user_id == sender_id:
        try:
            receiver_id = int(request.form.get("receiver_id", ""))
        except ValueError:
            flash("Choose a valid conversation recipient.", "error")
            return redirect(url_for("items.detail", item_id=item.id))
        existing_conversation = Message.query.filter_by(
            item_id=item.id,
            sender_id=receiver_id,
            receiver_id=sender_id,
        ).first()
        if not existing_conversation:
            flash("You can only reply to a conversation about this report.", "error")
            return redirect(url_for("items.detail", item_id=item.id))
    else:
        if item.status != "ACTIVE":
            flash("This item is no longer accepting messages.", "error")
            return redirect(url_for("items.detail", item_id=item.id))
        receiver_id = item.user_id

    db.session.add(Message(
        sender_id=sender_id,
        receiver_id=receiver_id,
        item_id=item.id,
        message=body
    ))
    db.session.commit()
    flash("Message sent.", "success")
    return redirect(url_for("items.detail", item_id=item.id))

@items_bp.get("/mine/reports")
def mine():
    if not login_required():
        return redirect(url_for("auth.login"))
    items = Item.query.filter_by(user_id=session["user_id"]).order_by(Item.created_at.desc()).all()
    claims = Claim.query.filter_by(claimant_id=session["user_id"]).order_by(Claim.created_at.desc()).all()
    return render_template("my_reports.html", items=items, claims=claims)

@items_bp.post("/<int:item_id>/status")
def update_status(item_id):
    if not login_required():
        return redirect(url_for("auth.login"))
    item = db.get_or_404(Item, item_id)
    if item.user_id != session["user_id"] and session.get("role") != "ADMIN":
        return "Forbidden", 403

    new_status = request.form.get("status", "").upper()
    if new_status not in {"ACTIVE", "CLAIMED", "RETURNED", "CLOSED"}:
        return "Invalid status", 400

    item.status = new_status
    if new_status in {"RETURNED", "CLOSED"}:
        reject_pending_claims(item.id)
    db.session.commit()
    flash("Item status updated.", "success")
    return redirect(url_for("items.detail", item_id=item.id))

@items_bp.post("/<int:item_id>/delete")
def delete_item(item_id):
    if not login_required():
        return redirect(url_for("auth.login"))
    item = db.get_or_404(Item, item_id)
    if item.user_id != session["user_id"] and session.get("role") != "ADMIN":
        return "Forbidden", 403

    image_filename = item.image_filename
    db.session.delete(item)
    db.session.commit()
    delete_image_file(image_filename)
    flash("Report deleted.", "success")
    return redirect(url_for("items.mine"))

def possible_matches(item):
    if item.status != "ACTIVE":
        return []

    opposite = "FOUND" if item.item_type == "LOST" else "LOST"
    candidates = Item.query.filter(
        Item.item_type == opposite,
        Item.status == "ACTIVE",
        Item.id != item.id
    ).all()

    def score(candidate):
        points = 0
        if candidate.category.lower() == item.category.lower():
            points += 30
        if candidate.location.lower() == item.location.lower():
            points += 25

        date_gap = abs((candidate.event_date - item.event_date).days)
        if date_gap == 0:
            points += 20
        elif date_gap == 1:
            points += 15
        elif date_gap <= 3:
            points += 8

        source_words = set(re.findall(r"[a-zA-Z0-9]+", f"{item.item_name} {item.description} {item.identifying_features or ''}".lower()))
        candidate_words = set(re.findall(r"[a-zA-Z0-9]+", f"{candidate.item_name} {candidate.description} {candidate.identifying_features or ''}".lower()))
        overlap = len(source_words & candidate_words)
        points += min(overlap * 3, 15)
        return points

    scored = [(candidate, score(candidate)) for candidate in candidates]
    scored = [(c, s) for c, s in scored if s >= 45]
    scored.sort(key=lambda x: x[1], reverse=True)
    return scored[:5]
