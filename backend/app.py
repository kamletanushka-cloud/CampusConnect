"""CampusConnect backend — Flask + Supabase.

Login + role authorization: student / organizer / admin accounts log in at
POST /api/auth/login and receive a signed token. Every /api route except
login requires that token, and each role can only reach its own data:
students register and see their own registrations, organizers see attendees
only for their own events, admins see everything.

Tables:
  users(id uuid, email text, role text)
  events(id uuid, organizer_id uuid, title text, capacity int, status text)
  registrations(id uuid, user_id uuid, event_id uuid, created_at timestamptz)

Endpoints:
  GET  /                                  health + endpoint list
  GET  /api/events                        browse events
  GET  /api/events/<id>                   event details
  POST /api/registrations                 {user_id, event_id} -> 201 / 409 duplicate or full
  GET  /api/me/registrations?user_id=...  a user's registrations
  GET  /api/events/<id>/registrations?organizer_id=...  attendee list
"""
import base64
import hashlib
import hmac
import json
import os
import time
from functools import wraps

from flask import Flask, g, jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash
from flask_cors import CORS

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

app = Flask(__name__)
CORS(app, resources={r"/*": {"origins": "*"}})

_supabase = None


def get_supabase():
    """Lazily create the Supabase client (keeps import/test light)."""
    global _supabase
    if _supabase is None:
        from supabase import create_client
        url = os.environ.get("SUPABASE_URL")
        key = os.environ.get("SUPABASE_PUBLISHABLE_KEY")
        if not url or not key:
            raise RuntimeError(
                "SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY must be set"
            )
        _supabase = create_client(url, key)
    return _supabase


# --- Login accounts -------------------------------------------------------
# Demo accounts for the college project. Passwords are stored hashed, never
# in plain text. In production these move to Supabase Auth + RLS policies.
# Override any password/secret via environment variables on Render.
AUTH_SECRET = os.environ.get("AUTH_SECRET", "campusconnect-dev-secret-change-me")
ACCOUNTS = {
    "student@campusconnect.app": {
        "id": "de000000-0000-4000-8000-000000000003",
        "name": "Demo Student",
        "role": "student",
        "password_hash": generate_password_hash(
            os.environ.get("STUDENT_PASSWORD", "student123")),
    },
    "organizer@campusconnect.app": {
        "id": "de000000-0000-4000-8000-000000000001",
        "name": "Demo Organizer",
        "role": "organizer",
        "password_hash": generate_password_hash(
            os.environ.get("ORGANIZER_PASSWORD", "organizer123")),
    },
    "admin@campusconnect.app": {
        "id": "de000000-0000-4000-8000-000000000002",
        "name": "Campus Admin",
        "role": "admin",
        "password_hash": generate_password_hash(
            os.environ.get("ADMIN_PASSWORD", "admin123")),
    },
}


def make_token(account, email):
    payload = {"sub": account["id"], "email": email, "name": account["name"],
               "role": account["role"], "exp": int(time.time()) + 12 * 3600}
    body = base64.urlsafe_b64encode(
        json.dumps(payload).encode()).decode().rstrip("=")
    sig = hmac.new(AUTH_SECRET.encode(), body.encode(),
                   hashlib.sha256).hexdigest()
    return body + "." + sig


def read_token(token):
    try:
        body, sig = token.rsplit(".", 1)
        expected = hmac.new(AUTH_SECRET.encode(), body.encode(),
                            hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        payload = json.loads(base64.urlsafe_b64decode(
            body + "=" * (-len(body) % 4)))
        if payload.get("exp", 0) < time.time():
            return None
        return payload
    except Exception:
        return None


def require_role(*roles):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            header = request.headers.get("Authorization", "")
            token = header[7:] if header.startswith("Bearer ") else ""
            user = read_token(token)
            if not user:
                return jsonify({"error": "Login required"}), 401
            if roles and user.get("role") not in roles:
                return jsonify(
                    {"error": "Your role cannot access this"}), 403
            g.user = user
            return view(*args, **kwargs)
        return wrapped
    return decorator


@app.post("/api/auth/login")
def login():
    body = request.get_json(silent=True) or {}
    email = str(body.get("email", "")).strip().lower()
    account = ACCOUNTS.get(email)
    if not account or not check_password_hash(
            account["password_hash"], str(body.get("password", ""))):
        return jsonify({"error": "Wrong email or password"}), 401
    return jsonify({
        "token": make_token(account, email),
        "user": {"id": account["id"], "email": email,
                 "name": account["name"], "role": account["role"]},
    })


@app.get("/api/auth/me")
@require_role()
def me():
    return jsonify(g.user)


def rows(result):
    return getattr(result, "data", None) or []


@app.get("/")
def index():
    return jsonify({
        "service": "CampusConnect API",
        "status": "ok",
        "endpoints": [
            "GET /api/events",
            "GET /api/events/<id>",
            "POST /api/registrations",
            "POST /api/auth/login",
            "GET /api/me/registrations (student token)",
            "GET /api/events/<id>/registrations (organizer/admin token)",
        ],
    })


def with_counts(sb, events):
    """Attach registered_count/seats_left using ONE registrations query."""
    counts = {}
    for reg in rows(sb.table("registrations").select("event_id").execute()):
        eid = str(reg.get("event_id"))
        counts[eid] = counts.get(eid, 0) + 1
    for event in events:
        count = counts.get(str(event.get("id")), 0)
        event["registered_count"] = count
        capacity = event.get("capacity")
        event["seats_left"] = max(capacity - count, 0) if capacity is not None else None
    return events


@app.get("/api/events")
@require_role()
def list_events():
    try:
        sb = get_supabase()
        events = rows(sb.table("events").select("*").execute())
        return jsonify(with_counts(sb, events))
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.get("/api/events/<event_id>")
@require_role()
def event_detail(event_id):
    try:
        result = (
            get_supabase().table("events").select("*")
            .eq("id", event_id).execute()
        )
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500
    data = rows(result)
    if not data:
        return jsonify({"error": "Event not found"}), 404
    return jsonify(with_counts(get_supabase(), data)[0])


@app.post("/api/registrations")
@require_role("student")
def create_registration():
    body = request.get_json(silent=True) or {}
    user_id = g.user["sub"]  # from token, never trusted from client
    event_id = body.get("event_id")
    if not user_id or not event_id:
        return jsonify({"error": "user_id and event_id are required"}), 400
    sb = get_supabase()
    try:
        event = rows(sb.table("events").select("*").eq("id", event_id).execute())
        if not event:
            return jsonify({"error": "Event not found"}), 404
        existing = rows(
            sb.table("registrations").select("*")
            .eq("user_id", user_id).eq("event_id", event_id).execute()
        )
        if existing:
            return jsonify({"error": "Already registered for this event"}), 409
        capacity = event[0].get("capacity")
        if capacity is not None:
            registered = rows(
                sb.table("registrations").select("id")
                .eq("event_id", event_id).execute()
            )
            if len(registered) >= capacity:
                return jsonify({"error": "Event is full"}), 409
        created = sb.table("registrations").insert(
            {"user_id": user_id, "event_id": event_id}
        ).execute()
    except Exception as exc:
        message = str(exc).lower()
        if "duplicate" in message or "unique" in message:
            return jsonify({"error": "Already registered for this event"}), 409
        return jsonify({"error": str(exc)}), 500
    data = rows(created)
    return jsonify(data[0] if data else {"user_id": user_id, "event_id": event_id}), 201


@app.get("/api/me/registrations")
@require_role("student")
def my_registrations():
    user_id = g.user["sub"]
    try:
        result = (
            get_supabase().table("registrations").select("*")
            .eq("user_id", user_id).execute()
        )
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500
    return jsonify(rows(result))


@app.get("/api/events/<event_id>/registrations")
@require_role("organizer", "admin")
def event_registrations(event_id):
    organizer_id = g.user["sub"] if g.user["role"] == "organizer" else None
    sb = get_supabase()
    try:
        event = rows(sb.table("events").select("*").eq("id", event_id).execute())
        if not event:
            return jsonify({"error": "Event not found"}), 404
        if organizer_id and str(event[0].get("organizer_id")) != str(organizer_id):
            return jsonify({"error": "Only the organizer can view attendees"}), 403
        result = (
            sb.table("registrations").select("*")
            .eq("event_id", event_id).execute()
        )
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500
    return jsonify(rows(result))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5001)), debug=True)
