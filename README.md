# Weather-Aware Truck Routing (Spotter Assessment)

A React + Django web application that helps a truck driver choose the safest route based on weather, load weight, and travel time.

> **Status:** Phase 0 (Bootstrap) — project structure, environment setup, and health check endpoint. Business logic will be implemented in subsequent phases according to `SPOTTER_BUILD_GUIDE.md`.

## Tech Stack

- **Backend:** Python 3.12, Django 5, Django REST Framework, `django-cors-headers`, `whitenoise`, `gunicorn`, `python-dotenv`, `pytest`
- **Frontend:** React 18, Vite, Tailwind CSS, `react-leaflet`, `leaflet`, `leaflet.heat`, `lucide-react`

## Local Setup (Bootstrap)

### Backend
```bash
cd backend
python -m venv venv
# Windows PowerShell:
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env
python manage.py runserver
```

Run backend tests:
```bash
cd backend
pytest
```

### Frontend
```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```
