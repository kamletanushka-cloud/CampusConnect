# CampusConnect

MCA college project backend — Flask + Supabase, deployed on Render.
No authentication/authorization (per brief); CORS allows any origin.

## Tables
- `users(id, email, role)`
- `events(id, organizer_id, title, capacity, status)`
- `registrations(id, user_id, event_id, created_at)`

Schema and API references: `backend/dbschema.jpeg`, `backend/api.png`, `backend/database.png`.

## API
| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/events` | Browse events |
| GET | `/api/events/<id>` | Event details |
| POST | `/api/registrations` | Create registration `{user_id, event_id}` → 201, or 409 duplicate/full |
| GET | `/api/me/registrations?user_id=<uuid>` | A user's registrations |
| GET | `/api/events/<id>/registrations?organizer_id=<uuid>` | Attendee list |

## Run locally
```bash
cd backend
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
# create backend/.env with SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY
python app.py
```
Then open http://127.0.0.1:5001/api/events

## Deploy (Render)
Blueprint from `render.yaml` (root `backend/`, start `gunicorn app:app`, free plan).
Set `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY` in Render environment variables.
