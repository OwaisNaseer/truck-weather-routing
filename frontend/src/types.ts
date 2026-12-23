export interface Place {
  label: string;
  lat: number;
  lon: number;
}

/** What the user typed. lat/lon are set once a suggestion is picked. */
export interface PlaceInput {
  query: string;
  lat: number | null;
  lon: number | null;
}

export type SampleInterval = 10 | 25 | 50;

export interface PlanRequest {
  origin: PlaceInput;
  destination: PlaceInput;
  departure_time: string;
  load_weight_lb: number;
  sample_interval_miles: SampleInterval;
}

export interface CheckpointWeather {
  wind_mph: number;
  gust_mph: number | null;
  rain_in_hr: number;
  snow_in_hr: number;
}

export interface CheckpointRisk {
  level: number;
  label: string;
  wind_level: number;
  rain_level: number;
  snow_level: number;
  load_rule_applied: boolean;
  reasons: string[];
}

export interface Checkpoint {
  index: number;
  mile: number;
  lat: number;
  lon: number;
  eta: string;
  /** null when the forecast does not reach the ETA */
  weather: CheckpointWeather | null;
  risk: CheckpointRisk | null;
}

export interface Segment {
  from_mile: number;
  to_mile: number;
  level: number | null;
  coordinates: [number, number][];
}

export interface RouteSummary {
  no_travel_miles: number;
  severe_miles: number;
  high_miles: number;
  moderate_miles: number;
  low_miles: number;
  unknown_miles: number;
  average_risk: number;
  max_level: number | null;
}

export interface RoutePlan {
  id: string;
  name: string;
  distance_miles: number;
  duration_seconds: number;
  arrival_time: string;
  label_position: { lat: number; lon: number };
  summary: RouteSummary;
  checkpoints: Checkpoint[];
  segments: Segment[];
  rank: number;
  recommended: boolean;
}

export interface Heatmap {
  start_time: string;
  hours: number;
  radius_miles: number;
  points: { lat: number; lon: number; values: number[] }[];
}

export interface Plan {
  origin: Place;
  destination: Place;
  departure_time: string;
  load_weight_lb: number;
  sample_interval_miles: SampleInterval;
  weather_grid_degrees: number;
  routes: RoutePlan[];
  recommendation: { route_id: string; reasons: string[]; advisory: string | null };
  heatmap: Heatmap;
}

/** A checkpoint the user picked in the table or on the map. */
export interface CheckpointFocus {
  routeId: string;
  index: number;
}
