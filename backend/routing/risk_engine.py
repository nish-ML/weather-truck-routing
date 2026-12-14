RISK_ORDER = {
    "Low": 1,
    "Moderate": 2,
    "High": 3,
    "Severe": 4,
    "No Travel": 5,
}


def classify_wind(wind_mph: float) -> str:
    if wind_mph >= 55:
        return "No Travel"
    if wind_mph >= 45:
        return "Severe"
    if wind_mph >= 35:
        return "High"
    if wind_mph >= 25:
        return "Moderate"
    return "Low"


def classify_rain(rain_in_hr: float) -> str:
    if rain_in_hr > 1.00:
        return "No Travel"
    if rain_in_hr >= 0.50:
        return "Severe"
    if rain_in_hr >= 0.25:
        return "High"
    if rain_in_hr >= 0.10:
        return "Moderate"
    return "Low"


def classify_snow(snow_in_hr: float) -> str:
    if snow_in_hr > 3.0:
        return "No Travel"
    if snow_in_hr >= 2.0:
        return "Severe"
    if snow_in_hr >= 1.0:
        return "High"
    if snow_in_hr >= 0.5:
        return "Moderate"
    return "Low"


def apply_load_rules(base_risk: str, wind_mph: float, load_weight_lbs: float) -> str:
    risk = base_risk
    if wind_mph >= 55:
        return "No Travel"
    if 45 <= wind_mph <= 54 and load_weight_lbs > 30000:
        return "No Travel"
    if 35 <= wind_mph <= 44 and load_weight_lbs > 40000:
        if RISK_ORDER[risk] < RISK_ORDER["Severe"]:
            risk = "Severe"
    return risk


def checkpoint_risk(wind_mph: float, rain_in_hr: float, snow_in_hr: float, load_weight_lbs: float) -> str:
    worst_base = max(
        [classify_wind(wind_mph), classify_rain(rain_in_hr), classify_snow(snow_in_hr)],
        key=lambda r: RISK_ORDER[r],
    )
    return apply_load_rules(worst_base, wind_mph, load_weight_lbs)


def recommend_route(routes: list[dict]) -> dict:
    return min(
        routes,
        key=lambda r: (
            r["severe_miles"],
            r["high_miles"],
            r["avg_risk_score"],
            r["duration_seconds"],
        ),
    )