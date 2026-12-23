import { useEffect, useState } from "react";
import { formatDateTime } from "../lib/format";
import { RISK_LEVELS } from "../lib/risk";
import type { Heatmap } from "../types";

interface Props {
  heatmap: Heatmap;
  hour: number;
  visible: boolean;
  onHourChange: (hour: number) => void;
  onVisibleChange: (visible: boolean) => void;
}

const FRAME_MS = 450;

/** Forecast slider for the corridor heatmap, with play/pause and the risk legend. */
export default function HeatmapControl({ heatmap, hour, visible, onHourChange, onVisibleChange }: Props) {
  const [playing, setPlaying] = useState(false);

  useEffect(() => {
    if (!playing) return;
    const timer = window.setInterval(() => {
      onHourChange(hour >= heatmap.hours ? 0 : hour + 1);
    }, FRAME_MS);
    return () => window.clearInterval(timer);
  }, [playing, hour, heatmap.hours, onHourChange]);

  const forecastTime = new Date(new Date(heatmap.start_time).getTime() + hour * 3600 * 1000);

  return (
    <div className="heatmap-control">
      <div className="heatmap-top">
        <label className="toggle">
          <input
            type="checkbox"
            checked={visible}
            onChange={(event) => {
              onVisibleChange(event.target.checked);
              if (!event.target.checked) setPlaying(false);
            }}
          />
          Weather heatmap
        </label>
        <span className="heatmap-time">
          <b>+{hour} h</b> · {formatDateTime(forecastTime)}
        </span>
      </div>

      <div className="heatmap-slider">
        <button
          type="button"
          className="play"
          disabled={!visible}
          onClick={() => setPlaying((p) => !p)}
          aria-label={playing ? "Pause forecast animation" : "Play forecast animation"}
        >
          {playing ? "❚❚" : "▶"}
        </button>
        <input
          type="range"
          min={0}
          max={heatmap.hours}
          step={1}
          value={hour}
          disabled={!visible}
          aria-label="Forecast hour after departure"
          onChange={(event) => {
            setPlaying(false);
            onHourChange(Number(event.target.value));
          }}
        />
      </div>
      <div className="heatmap-ticks" aria-hidden="true">
        <span>Departure</span>
        <span>+12 h</span>
        <span>+24 h</span>
        <span>+36 h</span>
        <span>+48 h</span>
      </div>

      <ul className="legend">
        {RISK_LEVELS.map((level) => (
          <li key={level.label}>
            <span style={{ background: level.color }} />
            {level.label}
          </li>
        ))}
      </ul>
    </div>
  );
}
