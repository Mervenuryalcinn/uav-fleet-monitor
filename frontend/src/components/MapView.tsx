import L from "leaflet";
import { useEffect } from "react";
import { CircleMarker, MapContainer, Marker, Polyline, TileLayer, Tooltip, useMap, useMapEvents } from "react-leaflet";
import type { Vehicle } from "../types";

const TILE_URL =
  import.meta.env.VITE_TILE_URL ?? "https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png";
const TILE_ATTR =
  import.meta.env.VITE_TILE_ATTRIBUTION ??
  '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> &copy; <a href="https://carto.com/">CARTO</a>';

/** Araç işareti: yönüne göre döndürülmüş ok ucu. Renk duruma göre CSS'ten gelir. */
function vehicleIcon(v: Vehicle, selected: boolean) {
  return L.divIcon({
    className: "",
    iconSize: [34, 34],
    iconAnchor: [17, 17],
    html: `<div class="craft craft--${v.status}${selected ? " craft--selected" : ""}" style="--hdg:${v.heading_deg}deg">
      <svg viewBox="0 0 34 34" aria-hidden="true"><path d="M17 3 L27 29 L17 23 L7 29 Z"/></svg>
    </div>`,
  });
}

// Leaflet çizgi rengini SVG özniteliği olarak yazar; renkleri burada veriyoruz
const C = { amber: "#f2a541", sky: "#7fb6e6", ink: "#dde7ef", bg: "#0f1f2e" };
const routeColor = (s: Vehicle["status"]) => (s === "mission" ? C.amber : s === "returning" ? C.sky : C.ink);

const homeIcon = L.divIcon({
  className: "",
  iconSize: [22, 22],
  iconAnchor: [11, 11],
  html: `<div class="home-pad" title="Üs"></div>`,
});

function ClickToPlan({ active, onAdd }: { active: boolean; onAdd: (p: [number, number]) => void }) {
  useMapEvents({
    click(e) {
      if (active) onAdd([e.latlng.lat, e.latlng.lng]);
    },
  });
  return null;
}

function FollowSelected({ target }: { target: Vehicle | undefined }) {
  const map = useMap();
  const id = target?.id;
  useEffect(() => {
    if (target) map.flyTo([target.lat, target.lon], Math.max(map.getZoom(), 11), { duration: 0.6 });
    // yalnızca seçim değişince uç; her telemetri güncellemesinde değil
  }, [id]);
  return null;
}

interface Props {
  vehicles: Vehicle[];
  trails: Record<string, [number, number][]>;
  selectedId: string | null;
  onSelect: (id: string) => void;
  planning: boolean;
  plan: [number, number][];
  onAddPoint: (p: [number, number]) => void;
  center: [number, number];
}

export function MapView({ vehicles, trails, selectedId, onSelect, planning, plan, onAddPoint, center }: Props) {
  const selected = vehicles.find((v) => v.id === selectedId);

  return (
    <MapContainer
      center={center}
      zoom={10}
      className={`map${planning ? " map--planning" : ""}`}
      zoomControl={false}
      attributionControl
    >
      <TileLayer url={TILE_URL} attribution={TILE_ATTR} />
      <ClickToPlan active={planning} onAdd={onAddPoint} />
      <FollowSelected target={selected} />

      <Marker position={center} icon={homeIcon} />

      {selected && trails[selected.id]?.length > 1 && (
        <Polyline positions={trails[selected.id]} pathOptions={{ color: C.amber, weight: 2, opacity: 0.55, interactive: false }} />
      )}

      {selected && selected.waypoints.length > 0 && !planning && (
        <Polyline
          positions={[[selected.lat, selected.lon], ...selected.waypoints]}
          pathOptions={{ color: routeColor(selected.status), weight: 1.5, opacity: 0.8, dashArray: "2 6", interactive: false }}
        />
      )}

      {plan.length > 0 && selected && (
        <>
          <Polyline positions={[[selected.lat, selected.lon], ...plan]} pathOptions={{ color: C.amber, weight: 2, dashArray: "8 6", interactive: false }} />
          {plan.map((p, i) => (
            <CircleMarker key={i} center={p} radius={6} pathOptions={{ color: C.bg, weight: 2, fillColor: C.amber, fillOpacity: 1 }}>
              <Tooltip permanent direction="right" offset={[8, 0]} className="plan-label">
                {i + 1}
              </Tooltip>
            </CircleMarker>
          ))}
        </>
      )}

      {vehicles.map((v) => (
        <Marker
          key={v.id}
          position={[v.lat, v.lon]}
          icon={vehicleIcon(v, v.id === selectedId)}
          eventHandlers={{ click: () => onSelect(v.id) }}
          keyboard
          title={v.name}
        >
          <Tooltip direction="top" offset={[0, -14]} className="craft-label">
            {v.name}
          </Tooltip>
        </Marker>
      ))}
    </MapContainer>
  );
}
