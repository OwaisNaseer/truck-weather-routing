import { useCallback, useState } from "react";
import { planTrip } from "./api";
import CheckpointTable from "./components/CheckpointTable";
import HeatmapControl from "./components/HeatmapControl";
import RouteCard from "./components/RouteCard";
import RouteMap from "./components/RouteMap";
import TripForm from "./components/TripForm";
import { formatNumber } from "./lib/format";
import type { CheckpointFocus, Plan, PlanRequest } from "./types";

export default function App() {
  const [plan, setPlan] = useState<Plan | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selectedRouteId, setSelectedRouteId] = useState<string | null>(null);
  const [focus, setFocus] = useState<CheckpointFocus | null>(null);
  const [heatmapVisible, setHeatmapVisible] = useState(true);
  const [heatmapHour, setHeatmapHour] = useState(0);

  const submit = useCallback(async (request: PlanRequest) => {
    setLoading(true);
    setError(null);
    try {
      const result = await planTrip(request);
      setPlan(result);
      setSelectedRouteId(result.recommendation.route_id);
      setFocus(null);
      setHeatmapHour(0);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong.");
    } finally {
      setLoading(false);
    }
  }, []);

  const selectRoute = useCallback((routeId: string) => {
    setSelectedRouteId(routeId);
    setFocus((current) => (current && current.routeId !== routeId ? null : current));
  }, []);

  const selectedRoute = plan?.routes.find((route) => route.id === selectedRouteId) ?? null;
  const recommended = plan?.routes.find((route) => route.recommended) ?? null;

  return (
    <div className="app">
      <aside className="sidebar">
        <header className="brand">
          <h1>Weather-Aware Truck Routing</h1>
          <p>Compare three routes by weather risk, load weight and travel time.</p>
        </header>

        <TripForm loading={loading} onSubmit={submit} />

        {error && (
          <div className="alert error" role="alert">
            {error}
          </div>
        )}

        {plan && recommended && (
          <>
            <section className="recommendation" aria-live="polite">
              <h2>
                Take Route {recommended.id} <small>via {recommended.name}</small>
              </h2>
              <ul>
                {plan.recommendation.reasons.map((reason) => (
                  <li key={reason}>{reason}</li>
                ))}
              </ul>
              {plan.recommendation.advisory && <p className="alert warning">{plan.recommendation.advisory}</p>}
            </section>

            <section className="routes">
              <h2>
                Route options{" "}
                <small>
                  {formatNumber(plan.load_weight_lb)} lb · weather every {plan.sample_interval_miles} mi
                </small>
              </h2>
              {plan.routes
                .slice()
                .sort((a, b) => a.rank - b.rank)
                .map((route) => (
                  <RouteCard
                    key={route.id}
                    route={route}
                    selected={route.id === selectedRouteId}
                    onSelect={() => selectRoute(route.id)}
                  />
                ))}
              {plan.routes.length < 3 && (
                <p className="note">Only {plan.routes.length} distinct route(s) exist for this trip.</p>
              )}
            </section>

            {selectedRoute && <CheckpointTable route={selectedRoute} focus={focus} onFocus={setFocus} />}
          </>
        )}

        {!plan && !loading && !error && (
          <p className="hint">
            Enter a trip and press <b>Find safest route</b>. The map will show three routes coloured by weather risk,
            every weather checkpoint with its ETA, and a forecast heatmap along the corridor.
          </p>
        )}
      </aside>

      <main className="map-area">
        <RouteMap
          plan={plan}
          selectedRouteId={selectedRouteId}
          focus={focus}
          heatmapVisible={heatmapVisible}
          heatmapHour={heatmapHour}
          onSelectRoute={selectRoute}
          onFocus={setFocus}
        />
        {loading && (
          <div className="map-loading" role="status">
            <span className="spinner" /> Checking routes and weather…
          </div>
        )}
        {plan && (
          <HeatmapControl
            heatmap={plan.heatmap}
            hour={heatmapHour}
            visible={heatmapVisible}
            onHourChange={setHeatmapHour}
            onVisibleChange={setHeatmapVisible}
          />
        )}
      </main>
    </div>
  );
}
