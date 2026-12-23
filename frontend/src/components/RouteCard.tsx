import { formatDateTime, formatDuration, formatMiles } from "../lib/format";
import { RISK_LEVELS, UNKNOWN_RISK, riskStyle } from "../lib/risk";
import type { RoutePlan } from "../types";

interface Props {
  route: RoutePlan;
  selected: boolean;
  onSelect: () => void;
}

/** Stacked bar: how many miles of the route fall in each risk level. */
function RiskBar({ route }: { route: RoutePlan }) {
  const s = route.summary;
  const parts = [
    { miles: s.low_miles, style: RISK_LEVELS[0] },
    { miles: s.moderate_miles, style: RISK_LEVELS[1] },
    { miles: s.high_miles, style: RISK_LEVELS[2] },
    { miles: s.severe_miles, style: RISK_LEVELS[3] },
    { miles: s.no_travel_miles, style: RISK_LEVELS[4] },
    { miles: s.unknown_miles, style: UNKNOWN_RISK },
  ].filter((part) => part.miles > 0);

  return (
    <div className="risk-bar" role="img" aria-label={parts.map((p) => `${p.style.label} ${formatMiles(p.miles)}`).join(", ")}>
      {parts.map((part) => (
        <span
          key={part.style.label}
          style={{ flexGrow: part.miles, background: part.style.color }}
          title={`${part.style.label}: ${formatMiles(part.miles)}`}
        />
      ))}
    </div>
  );
}

export default function RouteCard({ route, selected, onSelect }: Props) {
  const s = route.summary;
  const worst = riskStyle(s.max_level);

  return (
    <button type="button" className={`route-card${selected ? " selected" : ""}`} onClick={onSelect} aria-pressed={selected}>
      <div className="route-card-head">
        <span className="route-id">{route.id}</span>
        <span className="route-name">
          <strong>{formatDuration(route.duration_seconds)}</strong> · {formatMiles(route.distance_miles)}
          <small>via {route.name}</small>
        </span>
        {route.recommended && <span className="badge recommended">Recommended</span>}
      </div>

      <RiskBar route={route} />

      <dl className="route-stats">
        <div>
          <dt>Severe</dt>
          <dd>{formatMiles(s.severe_miles)}</dd>
        </div>
        <div>
          <dt>High</dt>
          <dd>{formatMiles(s.high_miles)}</dd>
        </div>
        <div>
          <dt>Avg risk</dt>
          <dd>{s.average_risk.toFixed(2)}</dd>
        </div>
        <div>
          <dt>Worst</dt>
          <dd style={{ color: worst.color }}>{worst.label}</dd>
        </div>
      </dl>

      <p className="route-arrival">
        Arrives {formatDateTime(route.arrival_time)}
        {s.no_travel_miles > 0 && <span className="warn"> · {formatMiles(s.no_travel_miles)} No Travel</span>}
      </p>
    </button>
  );
}
