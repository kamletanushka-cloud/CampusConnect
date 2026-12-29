# CampusConnect

Campus events platform — MCA college project. Discover events, register in one click, and switch between Student, Organizer and Admin views with no sign-in friction.

**Live frontend:** https://campusconnect-frontend-blond.vercel.app
**Live backend API:** https://campusconnect-l87k.onrender.com/api/events

## What it does
- **Student** — browse/search 30 campus events, see seats left and status (Open / Full / Closed), register, view "My registrations"
- **Organizer** — hosted events, registration counts, fill rate, participant list per event
- **Admin** — platform stats and all-events overview
- Role switcher in the top-right; no authentication (per brief)

## Tech stack
- **Frontend:** HTML/CSS/JS, designed in Google Stitch, deployed on Vercel (`frontend/`)
- **Backend:** Python Flask REST API, CORS open, deployed on Render (`backend/`)
- **Database:** Supabase (PostgreSQL)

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
| GET | `/api/events/<id>/registrations?organizer_id=<uuid>` | Attendee list (organizer only) |

## Run locally
```bash
cd backend
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
# create backend/.env with SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY
python app.py
```
Then open http://127.0.0.1:5001/api/events
Frontend: open `frontend/index.html` or serve it with `python3 -m http.server` inside `frontend/`.

## Tests
```bash
cd backend && python -m pytest tests/ -q
```

## Deploy
- Backend: Render Blueprint from `render.yaml` (root `backend/`, start `gunicorn app:app`, free plan). Set `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY` in Render environment variables.
- Frontend: Vercel static project with Root Directory `frontend/`.
