import { STATUS_LABEL, type Vehicle } from "../types";
import { Gauge } from "./Gauge";

interface Props {
  vehicles: Vehicle[];
  selectedId: string | null;
  onSelect: (id: string) => void;
}

export function FleetList({ vehicles, selectedId, onSelect }: Props) {
  if (vehicles.length === 0) {
    return <p className="empty">Telemetri bekleniyor. Backend çalışıyor mu? Ağ teşhis sekmesinden kontrol edebilirsin.</p>;
  }
  return (
    <ul className="fleet" aria-label="Araçlar">
      {vehicles.map((v) => (
        <li key={v.id}>
          <button
            className={`fleet__item${v.id === selectedId ? " is-selected" : ""}`}
            onClick={() => onSelect(v.id)}
            aria-pressed={v.id === selectedId}
          >
            <span className="fleet__head">
              <span className="fleet__name">{v.name}</span>
              <span className={`status status--${v.status}`}>{STATUS_LABEL[v.status]}</span>
            </span>
            <Gauge label="Batarya" value={v.battery_pct} warn={35} crit={25} compact />
            <Gauge label="Veri bağı" value={v.link_quality} warn={55} crit={40} compact />
          </button>
        </li>
      ))}
    </ul>
  );
}
