import { useState } from "react";
import { localTimeZoneName, toLocalInputValue } from "../lib/format";
import type { PlaceInput as PlaceValue, PlanRequest, SampleInterval } from "../types";
import PlaceInput from "./PlaceInput";

interface Props {
  loading: boolean;
  onSubmit: (request: PlanRequest) => void;
}

const INTERVALS: SampleInterval[] = [10, 25, 50];
const MAX_DAYS_AHEAD = 10;

function defaultDeparture(): string {
  const date = new Date(Date.now() + 60 * 60 * 1000);
  date.setMinutes(0, 0, 0);
  return toLocalInputValue(date);
}

export default function TripForm({ loading, onSubmit }: Props) {
  // Prefilled with a sample trip so the first plan is one click away.
  const [origin, setOrigin] = useState<PlaceValue>({
    query: "Chicago, Illinois, United States",
    lat: 41.875562,
    lon: -87.624421,
  });
  const [destination, setDestination] = useState<PlaceValue>({
    query: "Denver, Colorado, United States",
    lat: 39.739236,
    lon: -104.984862,
  });
  const [departure, setDeparture] = useState(defaultDeparture);
  const [loadWeight, setLoadWeight] = useState("42000");
  const [interval, setIntervalMiles] = useState<SampleInterval>(25);

  const now = new Date();
  const latest = new Date(now.getTime() + MAX_DAYS_AHEAD * 24 * 60 * 60 * 1000);

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    onSubmit({
      origin,
      destination,
      departure_time: new Date(departure).toISOString(),
      load_weight_lb: Number(loadWeight),
      sample_interval_miles: interval,
    });
  };

  const swap = () => {
    setOrigin(destination);
    setDestination(origin);
  };

  return (
    <form className="trip-form" onSubmit={submit}>
      <div className="places">
        <PlaceInput label="Origin" placeholder="City or address" value={origin} onChange={setOrigin} />
        <button type="button" className="swap" onClick={swap} title="Swap origin and destination" aria-label="Swap origin and destination">
          ⇅
        </button>
        <PlaceInput label="Destination" placeholder="City or address" value={destination} onChange={setDestination} />
      </div>

      <div className="row">
        <div className="field">
          <label htmlFor="departure">Departure ({localTimeZoneName()})</label>
          <input
            id="departure"
            type="datetime-local"
            required
            value={departure}
            min={toLocalInputValue(new Date(now.getTime() - 60 * 60 * 1000))}
            max={toLocalInputValue(latest)}
            onChange={(event) => setDeparture(event.target.value)}
          />
        </div>
        <div className="field">
          <label htmlFor="load">Load weight (lb)</label>
          <input
            id="load"
            type="number"
            required
            min={0}
            max={200000}
            step={500}
            inputMode="numeric"
            value={loadWeight}
            onChange={(event) => setLoadWeight(event.target.value)}
          />
        </div>
      </div>

      <div className="field">
        <span className="field-label" id="interval-label">
          Check weather every
        </span>
        <div className="segmented" role="radiogroup" aria-labelledby="interval-label">
          {INTERVALS.map((miles) => (
            <button
              key={miles}
              type="button"
              role="radio"
              aria-checked={interval === miles}
              className={interval === miles ? "selected" : undefined}
              onClick={() => setIntervalMiles(miles)}
            >
              {miles} miles
            </button>
          ))}
        </div>
      </div>

      <button type="submit" className="primary" disabled={loading}>
        {loading ? "Checking routes and weather…" : "Find safest route"}
      </button>
    </form>
  );
}
