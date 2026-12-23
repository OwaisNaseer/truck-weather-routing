import type { FeatureCollection } from "geojson";
import type { ExpressionSpecification } from "maplibre-gl";
import { useEffect, useMemo, useRef, useState } from "react";
import Map, { Layer, Marker, NavigationControl, Popup, Source } from "react-map-gl/maplibre";
import type { MapLayerMouseEvent, MapRef } from "react-map-gl/maplibre";
import { formatDateTime, formatDuration, formatMiles } from "../lib/format";
import { RISK_LEVELS, UNKNOWN_RISK, riskStyle } from "../lib/risk";
import type { Checkpoint, CheckpointFocus, Plan } from "../types";

interface Props {
  plan: Plan | null;
  selectedRouteId: string | null;
  focus: CheckpointFocus | null;
  heatmapVisible: boolean;
  heatmapHour: number;
  onSelectRoute: (routeId: string) => void;
  onFocus: (focus: CheckpointFocus | null) => void;
}

const MAP_STYLE = "https://tiles.openfreemap.org/styles/positron";
const INITIAL_VIEW = { longitude: -96, latitude: 39, zoom: 3.4 };
const METERS_PER_MILE = 1609.344;
// Ground size of one pixel at zoom 0 on the equator, for MapLibre's 512 px tiles.
const METERS_PER_PIXEL_Z0 = 78271.517;
// Neighbouring heat points overlap. This factor makes a row of points with
// weight 1 reach a density of about 1 (the top of the colour ramp).
const HEAT_INTENSITY = 1.8;

/** Colour for a risk level stored in the feature's `level` property (-1 = no forecast). */
const LEVEL_COLOR: ExpressionSpecification = [
  "match",
  ["get", "level"],
  0, RISK_LEVELS[0].color,
  1, RISK_LEVELS[1].color,
  2, RISK_LEVELS[2].color,
  3, RISK_LEVELS[3].color,
  4, RISK_LEVELS[4].color,
  UNKNOWN_RISK.color,
];

const HEAT_COLOR: ExpressionSpecification = [
  "interpolate",
  ["linear"],
  ["heatmap-density"],
  0, "rgba(47,158,91,0)",
  0.05, "rgba(47,158,91,0.35)",
  0.25, "rgba(224,168,0,0.6)",
  0.5, "rgba(240,124,0,0.72)",
  0.75, "rgba(224,49,49,0.8)",
  1, "rgba(123,44,191,0.85)",
];

function CheckpointPopup({ routeId, checkpoint }: { routeId: string; checkpoint: Checkpoint }) {
  const style = riskStyle(checkpoint.risk?.level);
  const w = checkpoint.weather;
  return (
    <div className="popup">
      <div className="popup-head">
        <strong>
          Route {routeId} · mile {checkpoint.mile.toFixed(0)}
        </strong>
        <span className="chip" style={{ background: style.color }}>
          {style.label}
        </span>
      </div>
      <p>ETA {formatDateTime(checkpoint.eta)}</p>
      {w ? (
        <ul>
          <li>
            Wind {w.wind_mph.toFixed(0)} mph{w.gust_mph != null && ` (gusts ${w.gust_mph.toFixed(0)})`}
          </li>
          <li>Rain {w.rain_in_hr.toFixed(2)} in/hr</li>
          <li>Snow {w.snow_in_hr.toFixed(1)} in/hr</li>
        </ul>
      ) : (
        <p>The forecast does not reach this far ahead.</p>
      )}
      {checkpoint.risk?.load_rule_applied && <p className="note">Raised by the load weight rule.</p>}
    </div>
  );
}

export default function RouteMap({
  plan,
  selectedRouteId,
  focus,
  heatmapVisible,
  heatmapHour,
  onSelectRoute,
  onFocus,
}: Props) {
  const mapRef = useRef<MapRef>(null);
  const [loaded, setLoaded] = useState(false);
  const [cursor, setCursor] = useState("");

  const routeFeatures = useMemo<FeatureCollection>(
    () => ({
      type: "FeatureCollection",
      features: (plan?.routes ?? []).flatMap((route) =>
        route.segments.map((segment) => ({
          type: "Feature" as const,
          properties: { routeId: route.id, level: segment.level ?? -1 },
          geometry: { type: "LineString" as const, coordinates: segment.coordinates },
        })),
      ),
    }),
    [plan],
  );

  const checkpointFeatures = useMemo<FeatureCollection>(
    () => ({
      type: "FeatureCollection",
      features: (plan?.routes ?? []).flatMap((route) =>
        route.checkpoints.map((checkpoint) => ({
          type: "Feature" as const,
          properties: { routeId: route.id, index: checkpoint.index, level: checkpoint.risk?.level ?? -1 },
          geometry: { type: "Point" as const, coordinates: [checkpoint.lon, checkpoint.lat] },
        })),
      ),
    }),
    [plan],
  );

  // Every heat point carries one value per forecast hour (h0 ... h48). The
  // slider only switches which property the layer reads, so nothing is refetched
  // or rebuilt while it moves.
  const heatFeatures = useMemo<FeatureCollection>(
    () => ({
      type: "FeatureCollection",
      features: (plan?.heatmap.points ?? []).map((point) => ({
        type: "Feature" as const,
        properties: Object.fromEntries(point.values.map((value, hour) => [`h${hour}`, value])),
        geometry: { type: "Point" as const, coordinates: [point.lon, point.lat] },
      })),
    }),
    [plan],
  );

  // Heat radius is a fixed distance on the ground, so it doubles with each zoom level.
  const heatRadius = useMemo<ExpressionSpecification>(() => {
    const points = plan?.heatmap.points ?? [];
    const midLat = points.length ? points.reduce((sum, p) => sum + p.lat, 0) / points.length : 39;
    const radiusMeters = (plan?.heatmap.radius_miles ?? 30) * METERS_PER_MILE;
    const pixelsAtZoom0 = radiusMeters / (METERS_PER_PIXEL_Z0 * Math.cos((midLat * Math.PI) / 180));
    return ["interpolate", ["exponential", 2], ["zoom"], 0, pixelsAtZoom0, 22, pixelsAtZoom0 * 2 ** 22];
  }, [plan]);

  // Fit the whole trip when a new plan arrives.
  useEffect(() => {
    if (!plan || !loaded) return;
    let west = 180, south = 90, east = -180, north = -90;
    for (const route of plan.routes) {
      for (const segment of route.segments) {
        for (const [lon, lat] of segment.coordinates) {
          west = Math.min(west, lon);
          east = Math.max(east, lon);
          south = Math.min(south, lat);
          north = Math.max(north, lat);
        }
      }
    }
    mapRef.current?.fitBounds(
      [
        [west, south],
        [east, north],
      ],
      { padding: { top: 70, bottom: 150, left: 60, right: 60 }, duration: 900 },
    );
  }, [plan, loaded]);

  const focused = useMemo(() => {
    if (!plan || !focus) return null;
    const checkpoint = plan.routes.find((r) => r.id === focus.routeId)?.checkpoints[focus.index];
    return checkpoint ? { routeId: focus.routeId, checkpoint } : null;
  }, [plan, focus]);

  // Bring a checkpoint picked in the table into view.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !focused) return;
    const { lon, lat } = focused.checkpoint;
    if (!map.getBounds().contains([lon, lat])) {
      map.easeTo({ center: [lon, lat], duration: 600 });
    }
  }, [focused]);

  const onClick = (event: MapLayerMouseEvent) => {
    const feature = event.features?.[0];
    if (!feature) {
      onFocus(null);
      return;
    }
    const routeId = String(feature.properties.routeId);
    onSelectRoute(routeId);
    onFocus(feature.layer.id === "checkpoints" ? { routeId, index: Number(feature.properties.index) } : null);
  };

  const isSelected: ExpressionSpecification = ["==", ["get", "routeId"], selectedRouteId ?? ""];

  return (
    <Map
      ref={mapRef}
      initialViewState={INITIAL_VIEW}
      mapStyle={MAP_STYLE}
      interactiveLayerIds={plan ? ["checkpoints", "route-line"] : []}
      cursor={cursor}
      onLoad={() => setLoaded(true)}
      onClick={onClick}
      onMouseMove={(event) => setCursor(event.features?.length ? "pointer" : "")}
      attributionControl={{ compact: true }}
    >
      <NavigationControl position="top-right" showCompass={false} />

      <Source id="heat" type="geojson" data={heatFeatures}>
        <Layer
          id="heat"
          type="heatmap"
          layout={{ visibility: heatmapVisible ? "visible" : "none" }}
          paint={{
            "heatmap-weight": ["get", `h${heatmapHour}`],
            "heatmap-intensity": HEAT_INTENSITY,
            "heatmap-radius": heatRadius,
            "heatmap-color": HEAT_COLOR,
            "heatmap-opacity": 0.85,
          }}
        />
      </Source>

      <Source id="routes" type="geojson" data={routeFeatures}>
        <Layer
          id="route-casing"
          type="line"
          layout={{ "line-cap": "round", "line-join": "round", "line-sort-key": ["case", isSelected, 1, 0] }}
          paint={{
            "line-color": "#ffffff",
            "line-width": ["case", isSelected, 9, 6],
            "line-opacity": ["case", isSelected, 1, 0.7],
          }}
        />
        <Layer
          id="route-line"
          type="line"
          layout={{ "line-cap": "round", "line-join": "round", "line-sort-key": ["case", isSelected, 1, 0] }}
          paint={{
            "line-color": LEVEL_COLOR,
            "line-width": ["case", isSelected, 6, 3.5],
            "line-opacity": ["case", isSelected, 1, 0.6],
          }}
        />
      </Source>

      <Source id="checkpoints" type="geojson" data={checkpointFeatures}>
        <Layer
          id="checkpoints"
          type="circle"
          layout={{ "circle-sort-key": ["case", isSelected, 1, 0] }}
          paint={{
            "circle-color": LEVEL_COLOR,
            "circle-radius": ["case", isSelected, 5.5, 3.5],
            "circle-stroke-color": "#ffffff",
            "circle-stroke-width": ["case", isSelected, 2, 1],
            "circle-opacity": ["case", isSelected, 1, 0.7],
          }}
        />
      </Source>

      {plan && (
        <>
          <Marker longitude={plan.origin.lon} latitude={plan.origin.lat} anchor="center">
            <div className="endpoint start" title={`Origin: ${plan.origin.label}`} />
          </Marker>
          <Marker longitude={plan.destination.lon} latitude={plan.destination.lat} anchor="bottom">
            <div className="endpoint end" title={`Destination: ${plan.destination.label}`} />
          </Marker>

          {plan.routes.map((route) => (
            <Marker
              key={route.id}
              longitude={route.label_position.lon}
              latitude={route.label_position.lat}
              anchor="bottom"
              style={{ zIndex: route.id === selectedRouteId ? 2 : 1 }}
              onClick={(event) => {
                event.originalEvent.stopPropagation();
                onSelectRoute(route.id);
              }}
            >
              <div
                className={`route-label${route.id === selectedRouteId ? " selected" : ""}`}
                title={`${formatMiles(route.distance_miles)} via ${route.name}`}
              >
                <b>{route.id}</b>
                {formatDuration(route.duration_seconds)}
                <span className="dot" style={{ background: riskStyle(route.summary.max_level).color }} />
                {route.recommended && <span className="star">★ Best</span>}
              </div>
            </Marker>
          ))}
        </>
      )}

      {focused && (
        <Popup
          longitude={focused.checkpoint.lon}
          latitude={focused.checkpoint.lat}
          offset={12}
          closeOnClick={false}
          onClose={() => onFocus(null)}
          maxWidth="260px"
        >
          <CheckpointPopup routeId={focused.routeId} checkpoint={focused.checkpoint} />
        </Popup>
      )}
    </Map>
  );
}
