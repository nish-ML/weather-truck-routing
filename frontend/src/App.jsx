import { useEffect, useMemo, useState } from "react";
import { CircleMarker, MapContainer, Polyline, Popup, TileLayer, useMap } from "react-leaflet";

const API_BASE = import.meta.env.VITE_API_BASE || "http://127.0.0.1:8000/api";

const RISK_STYLE = {
  Low: { color: "#16a34a", badge: "bg-emerald-100 text-emerald-800 border-emerald-300" },
  Moderate: { color: "#eab308", badge: "bg-yellow-100 text-yellow-800 border-yellow-300" },
  High: { color: "#f97316", badge: "bg-orange-100 text-orange-800 border-orange-300" },
  Severe: { color: "#dc2626", badge: "bg-red-100 text-red-800 border-red-300" },
  "No Travel": { color: "#7f1d1d", badge: "bg-rose-950 text-white border-rose-900" },
};

const ROUTE_LINE_COLORS = ["#2563eb", "#7c3aed", "#0d9488"];

function FitRouteBounds({ coordinates }) {
  const map = useMap();
  useEffect(() => {
    if (Array.isArray(coordinates) && coordinates.length > 1) {
      map.fitBounds(coordinates, { padding: [36, 36] });
    }
  }, [coordinates, map]);
  return null;
}

function defaultDepartureLocal() {
  const d = new Date(Date.now() + 60 * 60 * 1000);
  d.setMinutes(0, 0, 0);
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export default function App() {
  const [origin, setOrigin] = useState("Denver, CO");
  const [destination, setDestination] = useState("Cheyenne, WY");
  const [departureLocal, setDepartureLocal] = useState(defaultDepartureLocal);
  const [loadWeightLbs, setLoadWeightLbs] = useState(45000);
  const [sampleIntervalMiles, setSampleIntervalMiles] = useState(25);
  const [forecastHourOffset, setForecastHourOffset] = useState(0);

  const [routes, setRoutes] = useState([]);
  const [recommendedRouteId, setRecommendedRouteId] = useState(null);
  const [selectedRouteId, setSelectedRouteId] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handlePlanRoutes(e) {
    e.preventDefault();
    setLoading(true);
    setError("");
    setForecastHourOffset(0);

    try {
      const isoDeparture = new Date(departureLocal).toISOString();
      const res = await fetch(`${API_BASE}/routes/plan/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          origin,
          destination,
          departure_datetime: isoDeparture,
          load_weight_lbs: Number(loadWeightLbs),
          sample_interval_miles: Number(sampleIntervalMiles),
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.error || "Failed to plan routes.");
      }
      const nextRoutes = data.routes || [];
      setRoutes(nextRoutes);
      setRecommendedRouteId(data.recommended_route_id || null);
      setSelectedRouteId(data.recommended_route_id || nextRoutes[0]?.id || null);
    } catch (err) {
      setError(err.message || "Request failed.");
    } finally {
      setLoading(false);
    }
  }

  const activeRoute = useMemo(
    () => routes.find((r) => r.id === selectedRouteId) || routes[0] || null,
    [routes, selectedRouteId]
  );

  const shiftedCheckpoints = useMemo(() => {
    if (!activeRoute?.checkpoints) return [];
    return activeRoute.checkpoints.map((cp) => {
      const slot = cp.forecast_48h?.[forecastHourOffset];
      const windAdj = slot ? slot.wind_mph : cp.wind_mph;
      const rainAdj = slot ? slot.rain_in_hr : cp.rain_in_hr;
      const snowAdj = slot ? slot.snow_in_hr : cp.snow_in_hr;
      const riskAdj = slot ? slot.risk : cp.risk;
      const shiftedEta = new Date(
        slot ? slot.eta : new Date(cp.eta).getTime() + forecastHourOffset * 3600 * 1000
      );
      const severityBoost =
        riskAdj === "No Travel"
          ? 1.0
          : riskAdj === "Severe"
          ? 0.85
          : riskAdj === "High"
          ? 0.65
          : riskAdj === "Moderate"
          ? 0.4
          : 0.2;
      const intensity = Math.min(1, Math.max(0.15, (Math.max(windAdj, 0) / 55) * 0.6 + severityBoost * 0.4));
      return {
        ...cp,
        shiftedEta,
        windAdj,
        rainAdj,
        snowAdj,
        riskAdj,
        intensity,
      };
    });
  }, [activeRoute, forecastHourOffset]);

  const allBoundsCoords = useMemo(() => {
    const pts = [];
    for (const r of routes) {
      for (const pt of r.coordinates || []) {
        pts.push(pt);
      }
    }
    return pts.length > 0 ? pts : [[39.7392, -104.9903]];
  }, [routes]);

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col">
      <header className="border-b border-slate-800 bg-slate-900 px-6 py-4 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-white">Weather-Aware Truck Routing</h1>
          <p className="text-xs text-slate-400">
            3 routes · Checkpoint weather & ETA · Load-weight risk rules · 0–48h corridor heatmap
          </p>
        </div>
        {recommendedRouteId && (
          <span className="rounded-full bg-emerald-500/15 border border-emerald-500/40 px-3 py-1 text-xs font-medium text-emerald-300">
            Recommended: {routes.find((r) => r.id === recommendedRouteId)?.name || recommendedRouteId}
          </span>
        )}
      </header>

      <div className="flex-1 grid grid-cols-1 lg:grid-cols-12">
        <aside className="lg:col-span-4 border-r border-slate-800 bg-slate-900/70 p-5 space-y-5 overflow-y-auto">
          <form onSubmit={handlePlanRoutes} className="space-y-3.5">
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">Origin</label>
              <input
                type="text"
                required
                value={origin}
                onChange={(e) => setOrigin(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-white focus:border-blue-500 focus:outline-none"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">Destination</label>
              <input
                type="text"
                required
                value={destination}
                onChange={(e) => setDestination(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-white focus:border-blue-500 focus:outline-none"
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Departure Date/Time</label>
                <input
                  type="datetime-local"
                  required
                  value={departureLocal}
                  onChange={(e) => setDepartureLocal(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-white focus:border-blue-500 focus:outline-none"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Load Weight (lb)</label>
                <input
                  type="number"
                  min={0}
                  step={500}
                  required
                  value={loadWeightLbs}
                  onChange={(e) => setLoadWeightLbs(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-white focus:border-blue-500 focus:outline-none"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">
                Weather Sampling Interval
              </label>
              <select
                value={sampleIntervalMiles}
                onChange={(e) => setSampleIntervalMiles(Number(e.target.value))}
                className="w-full rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-white focus:border-blue-500 focus:outline-none"
              >
                <option value={10}>Every 10 miles</option>
                <option value={25}>Every 25 miles</option>
                <option value={50}>Every 50 miles</option>
              </select>
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full rounded-lg bg-blue-600 hover:bg-blue-500 disabled:opacity-50 px-4 py-2.5 text-sm font-semibold text-white transition cursor-pointer"
            >
              {loading ? "Calculating Routes & Weather..." : "Plan Safe Truck Route"}
            </button>
          </form>

          {error && (
            <div className="rounded-lg border border-red-500/40 bg-red-950/60 p-3 text-xs text-red-200">
              {error}
            </div>
          )}

          {routes.length > 0 && (
            <div className="space-y-2.5">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Route Options ({routes.length})
              </h2>
              {routes.map((route, idx) => {
                const isRecommended = route.id === recommendedRouteId;
                const isSelected = activeRoute?.id === route.id;
                const hrs = (route.duration_seconds / 3600).toFixed(1);
                return (
                  <button
                    key={route.id}
                    type="button"
                    onClick={() => setSelectedRouteId(route.id)}
                    className={`w-full text-left rounded-xl border p-3.5 transition cursor-pointer ${
                      isSelected
                        ? "border-blue-400 bg-slate-800"
                        : "border-slate-800 bg-slate-900 hover:border-slate-700"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-sm text-white flex items-center gap-2">
                        <span
                          className="inline-block h-2.5 w-2.5 rounded-full"
                          style={{ backgroundColor: ROUTE_LINE_COLORS[idx % ROUTE_LINE_COLORS.length] }}
                        />
                        {route.name}
                      </span>
                      {isRecommended && (
                        <span className="rounded bg-emerald-500/20 px-2 py-0.5 text-[11px] font-semibold text-emerald-300">
                          Best Route
                        </span>
                      )}
                    </div>
                    <div className="mt-2 grid grid-cols-2 gap-1.5 text-xs text-slate-300">
                      <div>Distance: <span className="font-medium text-white">{route.distance_miles} mi</span></div>
                      <div>Travel Time: <span className="font-medium text-white">{hrs} hrs</span></div>
                      <div>Severe Mi: <span className="font-medium text-red-300">{route.severe_miles}</span></div>
                      <div>High Mi: <span className="font-medium text-orange-300">{route.high_miles}</span></div>
                      <div>Avg Risk: <span className="font-medium text-white">{route.avg_risk_score}</span></div>
                    </div>
                  </button>
                );
              })}
            </div>
          )}

          {activeRoute && (
            <div className="rounded-xl border border-slate-800 bg-slate-900 p-3.5 space-y-2">
              <div className="flex items-center justify-between text-xs">
                <label htmlFor="forecast-slider" className="font-semibold text-slate-200">
                  Corridor Forecast Horizon: +{forecastHourOffset}h
                </label>
                <span className="text-slate-400">0–48h</span>
              </div>
              <input
                id="forecast-slider"
                type="range"
                min={0}
                max={48}
                value={forecastHourOffset}
                onChange={(e) => setForecastHourOffset(Number(e.target.value))}
                className="w-full accent-blue-500 cursor-pointer"
              />
              <p className="text-[11px] text-slate-400">
                Shows real hourly forecast data at +{forecastHourOffset}h across the corridor and map.
              </p>
            </div>
          )}

          {shiftedCheckpoints.length > 0 && (
            <div className="space-y-2">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Checkpoints ({shiftedCheckpoints.length})
              </h3>
              <div className="max-h-60 overflow-y-auto space-y-1.5 pr-1">
                {shiftedCheckpoints.map((cp, i) => {
                  const style = RISK_STYLE[cp.riskAdj] || RISK_STYLE.Low;
                  return (
                    <div
                      key={`${cp.mile}-${i}`}
                      className="rounded-lg border border-slate-800 bg-slate-900/90 px-3 py-2 text-xs flex items-center justify-between gap-2"
                    >
                      <div>
                        <div className="font-medium text-white">
                          Mile {cp.mile} · {cp.shiftedEta.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                        </div>
                        <div className="text-[11px] text-slate-400">
                          Wind {cp.windAdj} mph · Rain {cp.rainAdj} in/h · Snow {cp.snowAdj} in/h
                        </div>
                      </div>
                      <span className={`rounded border px-2 py-0.5 text-[11px] font-semibold ${style.badge}`}>
                        {cp.riskAdj}
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </aside>

        <main className="lg:col-span-8 relative min-h-[460px]">
          <MapContainer center={[39.7392, -104.9903]} zoom={6} className="h-full w-full min-h-[460px] z-0">
            <TileLayer
              attribution='&copy; OpenStreetMap contributors'
              url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
            />
            <FitRouteBounds coordinates={allBoundsCoords} />

            {routes.map((route, idx) => {
              const isSelected = activeRoute?.id === route.id;
              return (
                <Polyline
                  key={route.id}
                  positions={route.coordinates || []}
                  pathOptions={{
                    color: ROUTE_LINE_COLORS[idx % ROUTE_LINE_COLORS.length],
                    weight: isSelected ? 6 : 3,
                    opacity: isSelected ? 0.95 : 0.45,
                  }}
                  eventHandlers={{
                    click: () => setSelectedRouteId(route.id),
                  }}
                />
              );
            })}

            {shiftedCheckpoints.map((cp, i) => {
              const style = RISK_STYLE[cp.riskAdj] || RISK_STYLE.Low;
              return (
                <div key={`cp-map-${cp.mile}-${i}`}>
                  <CircleMarker
                    center={[cp.lat, cp.lon]}
                    radius={14 + cp.intensity * 18}
                    pathOptions={{
                      color: style.color,
                      fillColor: style.color,
                      fillOpacity: 0.14 + cp.intensity * 0.25,
                      weight: 0,
                    }}
                  />
                  <CircleMarker
                    center={[cp.lat, cp.lon]}
                    radius={6}
                    pathOptions={{
                      color: "#ffffff",
                      fillColor: style.color,
                      fillOpacity: 1,
                      weight: 2,
                    }}
                  >
                    <Popup>
                      <div className="text-slate-900 text-xs space-y-1">
                        <div className="font-bold">Mile {cp.mile} — {cp.riskAdj}</div>
                        <div>ETA: {cp.shiftedEta.toLocaleString()}</div>
                        <div>Wind: {cp.windAdj} mph</div>
                        <div>Rain: {cp.rainAdj} in/hr · Snow: {cp.snowAdj} in/hr</div>
                      </div>
                    </Popup>
                  </CircleMarker>
                </div>
              );
            })}
          </MapContainer>
        </main>
      </div>
    </div>
  );
}