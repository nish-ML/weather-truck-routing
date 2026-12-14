from django.shortcuts import render
import math
import os
import time
from datetime import datetime, timedelta, timezone
import requests
from rest_framework.decorators import api_view
from rest_framework.response import Response
from .risk_engine import RISK_ORDER, checkpoint_risk, recommend_route

METERS_PER_MILE = 1609.344
ORS_DIRECTIONS_BASE = "https://api.heigit.org/openrouteservice"
PELIAS_GEOCODE_URL = "https://api.heigit.org/pelias/v1/search"
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 3958.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def geocode_place(place: str, api_key: str) -> tuple[float, float]:
    res = requests.get(
        PELIAS_GEOCODE_URL,
        params={"api_key": api_key, "text": place, "size": 1},
        timeout=15,
    )
    res.raise_for_status()
    coords = res.json()["features"][0]["geometry"]["coordinates"]
    return coords[1], coords[0]


def fetch_three_routes(orig_ll: tuple[float, float], dest_ll: tuple[float, float], api_key: str) -> list[dict]:
    headers = {"Authorization": api_key, "Content-Type": "application/json"}
    coords_pair = [
        [orig_ll[1], orig_ll[0]],
        [dest_ll[1], dest_ll[0]],
    ]

    for profile in ("driving-hgv", "driving-car"):
        body = {
            "coordinates": coords_pair,
            "alternative_routes": {
                "target_count": 3,
                "weight_factor": 1.6,
                "share_factor": 0.6,
            },
            "geometry": True,
        }
        res = requests.post(
            f"{ORS_DIRECTIONS_BASE}/v2/directions/{profile}/geojson",
            json=body,
            headers=headers,
            timeout=20,
        )
        if res.ok:
            features = res.json().get("features", [])[:3]
            if features:
                out = []
                for idx, feat in enumerate(features):
                    coords = [[pt[1], pt[0]] for pt in feat["geometry"]["coordinates"]]
                    summary = feat["properties"]["summary"]
                    out.append({
                        "id": f"route-{idx + 1}",
                        "name": f"Route {idx + 1} ({profile})",
                        "distance_miles": round(summary["distance"] / METERS_PER_MILE, 2),
                        "duration_seconds": int(summary["duration"]),
                        "coordinates": coords,
                    })
                return out

    fallback_res = requests.post(
        f"{ORS_DIRECTIONS_BASE}/v2/directions/driving-car/geojson",
        json={"coordinates": coords_pair, "geometry": True},
        headers=headers,
        timeout=20,
    )
    fallback_res.raise_for_status()
    features = fallback_res.json().get("features", [])[:3]
    out = []
    for idx, feat in enumerate(features):
        coords = [[pt[1], pt[0]] for pt in feat["geometry"]["coordinates"]]
        summary = feat["properties"]["summary"]
        out.append({
            "id": f"route-{idx + 1}",
            "name": f"Route {idx + 1}",
            "distance_miles": round(summary["distance"] / METERS_PER_MILE, 2),
            "duration_seconds": int(summary["duration"]),
            "coordinates": coords,
        })

    mid_lat = (orig_ll[0] + dest_ll[0]) / 2.0
    mid_lon = (orig_ll[1] + dest_ll[1]) / 2.0
    offsets = [(0.12, -0.18), (-0.12, 0.18)]
    for d_lat, d_lon in offsets:
        if len(out) >= 3:
            break
        alt_res = requests.post(
            f"{ORS_DIRECTIONS_BASE}/v2/directions/driving-car/geojson",
            json={
                "coordinates": [
                    [orig_ll[1], orig_ll[0]],
                    [mid_lon + d_lon, mid_lat + d_lat],
                    [dest_ll[1], dest_ll[0]],
                ],
                "geometry": True,
            },
            headers=headers,
            timeout=20,
        )
        if alt_res.ok and alt_res.json().get("features"):
            feat = alt_res.json()["features"][0]
            coords = [[pt[1], pt[0]] for pt in feat["geometry"]["coordinates"]]
            summary = feat["properties"]["summary"]
            idx = len(out) + 1
            out.append({
                "id": f"route-{idx}",
                "name": f"Route {idx} (Alt Corridor)",
                "distance_miles": round(summary["distance"] / METERS_PER_MILE, 2),
                "duration_seconds": int(summary["duration"]),
                "coordinates": coords,
            })

    return out


def fetch_hourly_weather(lat: float, lon: float) -> dict[str, tuple[float, float, float]]:
    params = {
        "latitude": round(lat, 3),
        "longitude": round(lon, 3),
        "hourly": "wind_speed_10m,rain,snowfall",
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "forecast_days": 3,
        "timezone": "UTC",
    }
    for attempt in range(3):
        try:
            res = requests.get(OPEN_METEO_URL, params=params, timeout=15)
            if res.status_code in (429, 500, 502, 503, 504):
                time.sleep(1.0 * (attempt + 1))
                continue
            res.raise_for_status()
            hourly = res.json()["hourly"]
            lookup = {}
            for i, t_str in enumerate(hourly["time"]):
                lookup[t_str[:13]] = (
                    float(hourly["wind_speed_10m"][i] or 0.0),
                    float(hourly["rain"][i] or 0.0),
                    float(hourly["snowfall"][i] or 0.0),
                )
            return lookup
        except requests.RequestException:
            if attempt == 2:
                return {}
            time.sleep(1.0 * (attempt + 1))
    return {}


def sample_checkpoints(route: dict, step_miles: int, departure_dt: datetime, load_weight_lbs: float) -> dict:
    coords = route["coordinates"]
    total_miles = route["distance_miles"]
    total_sec = route["duration_seconds"]
    avg_speed_mph = (total_miles / (total_sec / 3600.0)) if total_sec > 0 else 50.0

    checkpoints = []
    next_mile = 0.0
    cum_miles = 0.0
    weather_cache = {}

    for i in range(1, len(coords)):
        lat1, lon1 = coords[i - 1]
        lat2, lon2 = coords[i]
        seg_miles = haversine_miles(lat1, lon1, lat2, lon2)
        if seg_miles <= 0:
            continue

        while next_mile <= cum_miles + seg_miles and next_mile <= total_miles:
            frac = max(0.0, min(1.0, (next_mile - cum_miles) / seg_miles))
            c_lat = lat1 + frac * (lat2 - lat1)
            c_lon = lon1 + frac * (lon2 - lon1)
            elapsed_hours = next_mile / max(avg_speed_mph, 1.0)
            eta = departure_dt + timedelta(hours=elapsed_hours)
            hour_key = eta.astimezone(timezone.utc).strftime("%Y-%m-%dT%H")

            grid_key = (round(c_lat, 1), round(c_lon, 1))
            if grid_key not in weather_cache:
                weather_cache[grid_key] = fetch_hourly_weather(c_lat, c_lon)

            wind_mph, rain_in_hr, snow_in_hr = weather_cache[grid_key].get(hour_key, (0.0, 0.0, 0.0))
            risk = checkpoint_risk(wind_mph, rain_in_hr, snow_in_hr, load_weight_lbs)

            forecast_48h = []
            for h in range(49):
                h_eta = departure_dt + timedelta(hours=elapsed_hours + h)
                h_key = h_eta.astimezone(timezone.utc).strftime("%Y-%m-%dT%H")
                w_mph, r_in, s_in = weather_cache[grid_key].get(h_key, (0.0, 0.0, 0.0))
                h_risk = checkpoint_risk(w_mph, r_in, s_in, load_weight_lbs)
                forecast_48h.append({
                    "hour": h,
                    "eta": h_eta.isoformat(),
                    "wind_mph": round(w_mph, 1),
                    "rain_in_hr": round(r_in, 2),
                    "snow_in_hr": round(s_in, 2),
                    "risk": h_risk,
                })

            checkpoints.append({
                "mile": round(next_mile, 1),
                "lat": round(c_lat, 5),
                "lon": round(c_lon, 5),
                "eta": eta.isoformat(),
                "wind_mph": round(wind_mph, 1),
                "rain_in_hr": round(rain_in_hr, 2),
                "snow_in_hr": round(s_in, 2),
                "risk": risk,
                "forecast_48h": forecast_48h,
            })
            next_mile += step_miles

        cum_miles += seg_miles

    severe_miles = sum(step_miles for cp in checkpoints if cp["risk"] in ("Severe", "No Travel"))
    high_miles = sum(step_miles for cp in checkpoints if cp["risk"] == "High")
    avg_risk_score = (
        sum(RISK_ORDER[cp["risk"]] for cp in checkpoints) / len(checkpoints)
        if checkpoints
        else 1.0
    )

    return {
        **route,
        "severe_miles": severe_miles,
        "high_miles": high_miles,
        "avg_risk_score": round(avg_risk_score, 3),
        "checkpoints": checkpoints,
    }


@api_view(["POST"])
def plan_routes(request):
    try:
        api_key = os.getenv("OPENROUTESERVICE_API_KEY", "").strip()
        if not api_key:
            return Response({"error": "Missing OPENROUTESERVICE_API_KEY in backend/.env"}, status=400)

        origin = (request.data.get("origin") or "").strip()
        destination = (request.data.get("destination") or "").strip()
        departure_str = request.data.get("departure_datetime")
        load_weight_lbs = float(request.data.get("load_weight_lbs", 40000))
        step_miles = int(request.data.get("sample_interval_miles", 25))
        if step_miles not in (10, 25, 50):
            step_miles = 25

        if not origin or not destination or not departure_str:
            return Response({"error": "Origin, destination, and departure time are required."}, status=400)

        departure_dt = datetime.fromisoformat(str(departure_str).replace("Z", "+00:00"))
        if departure_dt.tzinfo is None:
            departure_dt = departure_dt.replace(tzinfo=timezone.utc)

        orig_ll = geocode_place(origin, api_key)
        dest_ll = geocode_place(destination, api_key)
        raw_routes = fetch_three_routes(orig_ll, dest_ll, api_key)

        evaluated = [
            sample_checkpoints(r, step_miles, departure_dt, load_weight_lbs)
            for r in raw_routes
        ]
        recommended = recommend_route(evaluated) if evaluated else None

        return Response({
            "origin": {"query": origin, "lat": orig_ll[0], "lon": orig_ll[1]},
            "destination": {"query": destination, "lat": dest_ll[0], "lon": dest_ll[1]},
            "recommended_route_id": recommended["id"] if recommended else None,
            "routes": evaluated,
        })
    except Exception as exc:
        return Response({"error": str(exc)}, status=500)