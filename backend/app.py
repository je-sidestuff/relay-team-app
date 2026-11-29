import functools
import os
import time
import uuid
import requests
from flask import Flask, jsonify, request, abort, session
from flask_cors import CORS

import users

app = Flask(__name__)
CORS(app)

# Dev mode is on by default; DEV_MODE=0 turns it off. In dev mode the UI
# shows a green border and the dev users are seeded.
DEV_MODE = os.environ.get("DEV_MODE", "1").lower() not in ("0", "false", "no", "off")
# Sessions are signed cookies; set SECRET_KEY outside dev mode.
app.secret_key = os.environ.get("SECRET_KEY") or (
    "dev-only-secret" if DEV_MODE else os.urandom(32)
)

user_store = users.make_store()
if DEV_MODE:
    users.seed_dev_users(user_store)


def public_user(user):
    if not user:
        return None
    return {"id": user["id"], "username": user["username"], "role": user["role"]}


def current_user():
    uid = session.get("user_id")
    return user_store.get_by_id(uid) if uid is not None else None


def current_permissions():
    """The logged-in user's role permissions; visitors get the default role's."""
    user = current_user()
    return users.permissions_for(user["role"] if user else users.DEFAULT_ROLE)


def require(permission):
    """Route decorator: 403 unless the current user (or visitor) has it."""

    def wrap(fn):
        @functools.wraps(fn)
        def inner(*args, **kwargs):
            if permission not in current_permissions():
                return jsonify({"error": f"requires {permission}"}), 403
            return fn(*args, **kwargs)

        return inner

    return wrap


def me_payload():
    return {"user": public_user(current_user()), "permissions": current_permissions()}


@app.get("/api/config")
def config():
    return jsonify({"dev_mode": DEV_MODE})


@app.get("/api/me")
def me():
    return jsonify(me_payload())


@app.post("/api/login")
def login():
    body = request.get_json(silent=True) or {}
    user = users.authenticate(user_store, body.get("username"), body.get("password"))
    if not user:
        return jsonify({"error": "Invalid username or password"}), 401
    session.clear()
    session["user_id"] = user["id"]
    return jsonify(me_payload())


@app.post("/api/logout")
def logout():
    session.clear()
    return jsonify(me_payload())


# ---- Users and roles ------------------------------------------------------


@app.get("/api/users")
@require("view_users")
def list_users():
    return jsonify(
        {
            "users": [public_user(u) for u in user_store.list()],
            # a list, not a dict: Flask sorts dict keys and the UI wants this order
            "roles": [
                {"name": name, "permissions": perms} for name, perms in users.ROLES.items()
            ],
        }
    )


@app.post("/api/users")
@require("manage_users")
def create_user():
    body = request.get_json(silent=True) or {}
    username = (body.get("username") or "").strip()
    password = body.get("password") or ""
    role = body.get("role") or users.DEFAULT_ROLE
    if not username or not password:
        return jsonify({"error": "username and password are required"}), 400
    if role not in users.ROLES:
        return jsonify({"error": f"unknown role {role!r}"}), 400
    if role != users.DEFAULT_ROLE and "manage_privileges" not in current_permissions():
        return jsonify({"error": "requires manage_privileges to set a role"}), 403
    if user_store.get_by_username(username):
        return jsonify({"error": f"user {username!r} already exists"}), 409
    users.create_user(user_store, username, password, role)
    return jsonify(public_user(user_store.get_by_username(username))), 201


@app.put("/api/users/<int:user_id>/role")
@require("manage_privileges")
def set_user_role(user_id):
    body = request.get_json(silent=True) or {}
    role = body.get("role")
    if role not in users.ROLES:
        return jsonify({"error": f"unknown role {role!r}"}), 400
    target = user_store.get_by_id(user_id)
    if not target:
        abort(404)
    me_ = current_user()
    if me_ and me_["id"] == user_id:
        return jsonify({"error": "you can't change your own role"}), 400
    user_store.set_role(user_id, role)
    return jsonify(public_user(user_store.get_by_id(user_id)))


@app.delete("/api/users/<int:user_id>")
@require("manage_users")
def delete_user(user_id):
    target = user_store.get_by_id(user_id)
    if not target:
        abort(404)
    me_ = current_user()
    if me_ and me_["id"] == user_id:
        return jsonify({"error": "you can't delete yourself"}), 400
    # Only someone who can manage privileges may remove an admin.
    if target["role"] == "admin" and "manage_privileges" not in current_permissions():
        return jsonify({"error": "only an admin can delete an admin"}), 403
    user_store.delete(user_id)
    return "", 204


# ---- Litter box room ------------------------------------------------------


@app.get("/api/litter-box")
@require("view_litter_box")
def litter_box():
    return jsonify(
        {
            "boxes": [
                {"name": "Box 1", "status": "clean"},
                {"name": "Box 2", "status": "needs scooping"},
                {"name": "Box 3", "status": "clean"},
            ]
        }
    )


# ---- Profiles ---------------------------------------------------------------

MAX_PICTURE_BYTES = 1024 * 1024


def avatar_url(user):
    if not user or not user["avatar_rev"]:
        return None
    return f"/api/users/{user['id']}/avatar?v={user['avatar_rev']}"


def profile_payload(user):
    return {
        "id": user["id"],
        "username": user["username"],
        "role": user["role"],
        "description": user["description"],
        "colour": user["colour"],
        "avatar_url": avatar_url(user),
        "can_colour": "cat_colourer" in users.permissions_for(user["role"]),
        # a list, not a dict: the dropdown wants this order
        "colours": [{"name": n, "value": v} for n, v in users.COLOURS.items()],
    }


def require_login():
    user = current_user()
    if not user:
        abort(401)
    return user


@app.get("/api/profile")
def get_profile():
    return jsonify(profile_payload(require_login()))


@app.put("/api/profile")
def update_profile():
    user = require_login()
    body = request.get_json(silent=True) or {}
    description = body.get("description", user["description"])
    colour = body.get("colour", user["colour"])
    if not isinstance(description, str) or len(description) > 500:
        return jsonify({"error": "description must be text of at most 500 characters"}), 400
    if colour and colour not in users.COLOURS.values():
        return jsonify({"error": "unknown colour"}), 400
    if colour != user["colour"] and "cat_colourer" not in current_permissions():
        return jsonify({"error": "requires cat_colourer to pick a colour"}), 403
    user_store.set_profile(user["id"], description, colour)
    return jsonify(profile_payload(user_store.get_by_id(user["id"])))


@app.post("/api/profile/picture")
def upload_picture():
    user = require_login()
    upload = request.files.get("picture")
    if upload is None:
        return jsonify({"error": "no picture was sent"}), 400
    data = upload.read(MAX_PICTURE_BYTES + 1)
    if len(data) > MAX_PICTURE_BYTES:
        return jsonify({"error": "that picture is over 1 MB"}), 413
    content_type = users.sniff_image(data)
    if not content_type:
        return jsonify({"error": "that isn't a picture (png, jpeg, gif, webp or svg)"}), 400
    user_store.set_avatar(user["id"], data, content_type)
    return jsonify(profile_payload(user_store.get_by_id(user["id"])))


@app.get("/api/users/<int:user_id>/avatar")
def get_avatar(user_id):
    found = user_store.get_avatar(user_id)
    if not found:
        abort(404)
    data, content_type = found
    resp = app.response_class(data, mimetype=content_type)
    # An uploaded picture is only ever an image: never let it run as a page.
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'; sandbox"
    resp.headers["Cache-Control"] = "private, max-age=3600"
    return resp


# ---- Cats ---------------------------------------------------------------
# Persistent (the users database); each cat remembers who created it, the
# border colour that creator had then, and who may see it.

CAT_API_URL = "https://api.thecatapi.com/v1/images/search"


def fetch_random_cat_image():
    resp = requests.get(CAT_API_URL, timeout=5)
    resp.raise_for_status()
    data = resp.json()
    return data[0]["url"]


def can_see_cat(cat):
    if cat["visibility"] == "everyone" or "cat_seer" in current_permissions():
        return True
    user = current_user()
    return bool(user) and cat["owner_id"] == user["id"]  # your own cats, always


def cat_payload(cat):
    owner = user_store.get_by_id(cat["owner_id"]) if cat["owner_id"] is not None else None
    return {
        "id": cat["id"],
        "name": cat["name"],
        "description": cat["description"],
        "image_url": cat["image_url"],
        "visibility": cat["visibility"],
        "border_colour": cat["border_colour"],
        "created_by": {
            "username": owner["username"] if owner else (cat["owner_name"] or "a visitor"),
            "description": owner["description"] if owner else "",
            "avatar_url": avatar_url(owner),
        },
    }


def visible_cat_or_404(cat_id):
    cat = user_store.cat_get(cat_id)
    if not cat or not can_see_cat(cat):
        abort(404)
    return cat


@app.get("/api/cats")
@require("view_gallery")
def list_cats():
    return jsonify([cat_payload(c) for c in user_store.cat_list() if can_see_cat(c)])


@app.post("/api/cats")
@require("view_gallery")
def create_cat():
    body = request.get_json(silent=True) or {}
    visibility = body.get("visibility") or "everyone"
    if visibility not in users.VISIBILITIES:
        return jsonify({"error": f"unknown visibility {visibility!r}"}), 400
    perms = current_permissions()
    if visibility != "everyone" and "cat_shower" not in perms:
        return jsonify({"error": "requires cat_shower to limit who sees a cat"}), 403
    image_url = body.get("image_url") or fetch_random_cat_image()
    user = current_user()
    colour = user["colour"] if user and "cat_colourer" in perms else ""
    cat = {
        "id": str(uuid.uuid4()),
        "name": (body.get("name") or "").strip() or "Unnamed Cat",
        "description": body.get("description", ""),
        "image_url": image_url,
        "owner_id": user["id"] if user else None,
        "owner_name": user["username"] if user else "",
        "border_colour": colour,
        "visibility": visibility,
        "created_at": time.time(),
    }
    user_store.cat_create(cat)
    return jsonify(cat_payload(cat)), 201


@app.get("/api/cats/<cat_id>")
@require("view_gallery")
def get_cat(cat_id):
    return jsonify(cat_payload(visible_cat_or_404(cat_id)))


@app.put("/api/cats/<cat_id>")
@require("view_gallery")
def update_cat(cat_id):
    cat = visible_cat_or_404(cat_id)
    body = request.get_json(silent=True) or {}
    user_store.cat_update(
        cat_id,
        body.get("name", cat["name"]),
        body.get("description", cat["description"]),
    )
    return jsonify(cat_payload(user_store.cat_get(cat_id)))


@app.delete("/api/cats/<cat_id>")
@require("view_gallery")
def delete_cat(cat_id):
    visible_cat_or_404(cat_id)
    user_store.cat_delete(cat_id)
    return "", 204


# ---- Relays, runners, team events, contact -----------------------------------
# One roster table (see users.KINDS). Anyone with the page's view permission
# reads it; manage_roster adds and removes entries.

ROSTER_PAGES = {
    "relays": ("relay", "view_relays"),
    "runners": ("runner", "view_runners"),
    "team-events": ("event", "view_team_events"),
}


def entry_payload(e):
    return {
        "id": e["id"],
        "name": e["name"],
        "detail": e["detail"],
        "when": e["when_text"],
        "created_by": e["created_by"],
    }


def _register_roster(path, kind, permission):
    def list_view():
        return jsonify([entry_payload(e) for e in user_store.entry_list(kind)])

    def create_view():
        if "manage_roster" not in current_permissions():
            return jsonify({"error": "requires manage_roster"}), 403
        body = request.get_json(silent=True) or {}
        name = (body.get("name") or "").strip()
        if not name:
            return jsonify({"error": "a name is required"}), 400
        user = current_user()
        entry = user_store.entry_create(
            kind, name, body.get("detail", ""), body.get("when", ""),
            user["username"] if user else "", time.time(),
        )
        return jsonify(entry_payload(entry)), 201

    app.add_url_rule(f"/api/{path}", f"list_{kind}", require(permission)(list_view))
    app.add_url_rule(
        f"/api/{path}", f"create_{kind}", require(permission)(create_view), methods=["POST"]
    )


for _path, (_kind, _perm) in ROSTER_PAGES.items():
    _register_roster(_path, _kind, _perm)


@app.delete("/api/roster/<int:entry_id>")
@require("manage_roster")
def delete_entry(entry_id):
    if not user_store.entry_get(entry_id):
        abort(404)
    user_store.entry_delete(entry_id)
    return "", 204


@app.post("/api/contact")
@require("contact_team")
def send_contact():
    body = request.get_json(silent=True) or {}
    text = (body.get("body") or "").strip()
    if not text:
        return jsonify({"error": "a message is required"}), 400
    user = current_user()
    user_store.message_create(
        (body.get("name") or (user["username"] if user else "")).strip(),
        (body.get("email") or "").strip(),
        text,
        user["id"] if user else None,
        time.time(),
    )
    return jsonify({"ok": True}), 201


@app.get("/api/contact/messages")
@require("view_messages")
def list_messages():
    return jsonify(
        [
            {"id": m["id"], "name": m["name"], "email": m["email"], "body": m["body"],
             "created_at": m["created_at"]}
            for m in user_store.message_list()
        ]
    )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5201)), debug=True)
