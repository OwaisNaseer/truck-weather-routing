import { formatDay, formatTime } from "../lib/format";
import { riskStyle } from "../lib/risk";
import type { CheckpointFocus, RoutePlan } from "../types";

interface Props {
  route: RoutePlan;
  focus: CheckpointFocus | null;
  onFocus: (focus: CheckpointFocus) => void;
}

export default function CheckpointTable({ route, focus, onFocus }: Props) {
  let lastDay = "";

  return (
    <section className="checkpoints">
      <h2>
        Route {route.id} checkpoints <small>{route.checkpoints.length} points · click a row to see it on the map</small>
      </h2>
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th>Mile</th>
              <th>ETA</th>
              <th>Wind</th>
              <th>Rain</th>
              <th>Snow</th>
              <th>Risk</th>
            </tr>
          </thead>
          <tbody>
            {route.checkpoints.map((checkpoint) => {
              const style = riskStyle(checkpoint.risk?.level);
              const day = formatDay(checkpoint.eta);
              const showDay = day !== lastDay;
              lastDay = day;
              const isFocused = focus?.routeId === route.id && focus.index === checkpoint.index;
              const w = checkpoint.weather;
              return (
                <tr
                  key={checkpoint.index}
                  className={isFocused ? "focused" : undefined}
                  tabIndex={0}
                  onClick={() => onFocus({ routeId: route.id, index: checkpoint.index })}
                  onKeyDown={(event) => {
                    if (event.key === "Enter") onFocus({ routeId: route.id, index: checkpoint.index });
                  }}
                >
                  <td>{checkpoint.mile.toFixed(0)}</td>
                  <td>
                    {showDay && <span className="day">{day}</span>}
                    {formatTime(checkpoint.eta)}
                  </td>
                  <td>{w ? `${w.wind_mph.toFixed(0)} mph` : "–"}</td>
                  <td>{w ? w.rain_in_hr.toFixed(2) : "–"}</td>
                  <td>{w ? w.snow_in_hr.toFixed(1) : "–"}</td>
                  <td>
                    <span className="chip" style={{ background: style.color }}>
                      {style.label}
                    </span>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="units">Rain and snow are in inches per hour, at the truck's arrival time for each point.</p>
    </section>
  );
}
