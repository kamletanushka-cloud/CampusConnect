import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import app as cc

EVENT = {"id": "e1", "organizer_id": "org1", "title": "Python Workshop", "capacity": 1, "status": "upcoming"}

class Result:
    def __init__(self, data): self.data = data

class Query:
    def __init__(self, sb, table):
        self.sb, self.table, self.filters, self.payload = sb, table, {}, None
    def select(self, *a): return self
    def insert(self, payload): self.payload = payload; return self
    def eq(self, k, v): self.filters[k] = v; return self
    def execute(self):
        data = self.sb.tables[self.table]
        if self.payload is not None:
            row = dict(self.payload, id="r-new")
            data.append(row)
            return Result([row])
        return Result([r for r in data if all(str(r.get(k)) == str(v) for k, v in self.filters.items())])

class FakeSB:
    def __init__(self):
        self.tables = {"events": [dict(EVENT)], "registrations": [], "users": []}
    def table(self, name): return Query(self, name)

def client():
    cc._supabase = FakeSB()
    return cc.app.test_client()

def test_index():
    r = client().get("/")
    assert r.status_code == 200 and r.get_json()["status"] == "ok"

def test_events_and_detail():
    c = client()
    assert c.get("/api/events").get_json()[0]["title"] == "Python Workshop"
    assert c.get("/api/events/e1").status_code == 200
    assert c.get("/api/events/nope").status_code == 404

def test_registration_flow():
    c = client()
    r = c.post("/api/registrations", json={"user_id": "u1", "event_id": "e1"})
    assert r.status_code == 201
    # duplicate -> 409
    assert c.post("/api/registrations", json={"user_id": "u1", "event_id": "e1"}).status_code == 409
    # capacity 1, second user -> full 409
    assert c.post("/api/registrations", json={"user_id": "u2", "event_id": "e1"}).status_code == 409
    assert len(c.get("/api/me/registrations?user_id=u1").get_json()) == 1
    assert c.get("/api/me/registrations").status_code == 400
    assert len(c.get("/api/events/e1/registrations?organizer_id=org1").get_json()) == 1
    assert c.get("/api/events/e1/registrations?organizer_id=other").status_code == 403

def test_events_include_registered_count():
    c = client()
    c.post("/api/registrations", json={"user_id": "u1", "event_id": "e1"})
    event = c.get("/api/events").get_json()[0]
    assert event["registered_count"] == 1 and event["seats_left"] == 0
    assert c.get("/api/events/e1").get_json()["registered_count"] == 1

def test_cors():
    r = client().get("/api/events", headers={"Origin": "https://example.com"})
    assert r.headers.get("Access-Control-Allow-Origin") in ("*", "https://example.com")
