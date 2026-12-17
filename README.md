# python-sample — Hotel Booking

Three-service Python app (same layout as the reference diagram):

| Service    | Tech                    | Access                   |
|------------|-------------------------|--------------------------|
| `frontend` | Flask + Jinja templates | public, http://localhost:8000 |
| `api`      | FastAPI + SQLAlchemy    | private, no published port (`API_URL`) |
| `db`       | `postgres:17-alpine`    | private, port 5432 (`DATABASE_URL`) |

## Run

```powershell
docker compose up --build
```

Open http://localhost:8000. Rooms are seeded automatically on first start.

## Features

- Search rooms by dates and guest count (booked rooms are filtered out)
- Book a room with overlap protection and price calculation
- Look up bookings by email and cancel them

## Run without Docker (SQLite)

```powershell
cd api; pip install -r requirements.txt
$env:DATABASE_URL="sqlite:///hotel.db"; uvicorn main:app --port 8001
# new terminal
cd frontend; pip install -r requirements.txt
$env:API_URL="http://localhost:8001"; flask --app app run --port 8000
```