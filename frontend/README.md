# Weather-Aware Truck Routing

Full-stack routing application built with **Django** (backend) and **React + Tailwind CSS + Leaflet** (frontend) for Spotter AI. Evaluates route options along sampled corridor checkpoints using **OpenRouteService / HeiGIT** for routing and **Open-Meteo** for hourly wind, rain, and snow forecasts, applying load-weight escalation rules and a `0–48h` forecast slider.

## Project Structure

- `backend/` — Django + DRF API (`POST /api/routes/plan/`), risk engine (`routing/risk_engine.py`), and unit tests (`routing/tests.py`).
- `frontend/` — React + Vite + Tailwind CSS + Leaflet map UI.

## Backend Setup

1. Open a terminal in `backend/` and create/activate a virtual environment:
   ```powershell
   python -m venv venv
   .\venv\Scripts\activate
   pip install -r requirements.txt