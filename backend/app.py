"""CampusConnect backend — Flask + Supabase.

No authentication/authorization (per project brief). CORS allows any origin
so any frontend URL can fetch from this backend.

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
import os

from flask import Flask, jsonify, request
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
            "GET /api/me/registrations?user_id=<uuid>",
            "GET /api/events/<id>/registrations?organizer_id=<uuid>",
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
def list_events():
    try:
        sb = get_supabase()
        events = rows(sb.table("events").select("*").execute())
        return jsonify(with_counts(sb, events))
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.get("/api/events/<event_id>")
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
def create_registration():
    body = request.get_json(silent=True) or {}
    user_id = body.get("user_id")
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
def my_registrations():
    user_id = request.args.get("user_id")
    if not user_id:
        return jsonify({"error": "user_id query parameter is required"}), 400
    try:
        result = (
            get_supabase().table("registrations").select("*")
            .eq("user_id", user_id).execute()
        )
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500
    return jsonify(rows(result))


@app.get("/api/events/<event_id>/registrations")
def event_registrations(event_id):
    organizer_id = request.args.get("organizer_id")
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
