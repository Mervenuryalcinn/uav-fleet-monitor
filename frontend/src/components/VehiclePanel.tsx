import { useState } from "react";
import { api } from "../api";
import { STATUS_LABEL, type Vehicle } from "../types";
import { CameraView } from "./CameraView";
import { Gauge } from "./Gauge";

interface Props {
  vehicle: Vehicle | undefined;
  planning: boolean;
  plan: [number, number][];
  onStartPlan: () => void;
  onCancelPlan: () => void;
  onClearPlan: () => void;
  onUndoPoint: () => void;
  canCommand: boolean;
}

const MAX_POINTS = 20;

export function VehiclePanel({
  vehicle,
  planning,
  plan,
  onStartPlan,
  onCancelPlan,
  onClearPlan,
  onUndoPoint,
  canCommand,
}: Props) {
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<{ tone: "ok" | "error"; text: string } | null>(null);

  if (!vehicle) {
    return (
      <section className="panel panel--empty">
        <p>Ayrıntılarını görmek ve görev atamak için listeden ya da haritadan bir araç seç.</p>
      </section>
    );
  }

  const run = async (fn: () => Promise<unknown>, okText: string) => {
    setBusy(true);
    setNotice(null);
    try {
      await fn();
      setNotice({ tone: "ok", text: okText });
      return true;
    } catch (e) {
      setNotice({ tone: "error", text: (e as Error).message });
      return false;
    } finally {
      setBusy(false);
    }
  };

  const sendMission = async () => {
    const ok = await run(() => api.sendMission(vehicle.id, plan), `Görev gönderildi: ${plan.length} nokta. Araç komutu birazdan uygulayacak.`);
    if (ok) onCancelPlan();
  };

  return (
    <section className="panel" aria-labelledby="panel-title">
      <header className="panel__head">
        <div>
          <h2 id="panel-title">{vehicle.name}</h2>
          <p className="panel__sub">
            {vehicle.model} modeli, {STATUS_LABEL[vehicle.status].toLowerCase()}
          </p>
        </div>
        <Compass heading={vehicle.heading_deg} />
      </header>

      <dl className="readouts">
        <div>
          <dt>İrtifa</dt>
          <dd>
            {Math.round(vehicle.alt_m).toLocaleString("tr-TR")}
            <small> m</small>
          </dd>
        </div>
        <div>
          <dt>Hız</dt>
          <dd>
            {Math.round(vehicle.speed_kmh)}
            <small> km/sa</small>
          </dd>
        </div>
        <div>
          <dt>Yön</dt>
          <dd>
            {Math.round(vehicle.heading_deg).toString().padStart(3, "0")}
            <small>°</small>
          </dd>
        </div>
        <div>
          <dt>Konum</dt>
          <dd className="readouts__coord">
            {vehicle.lat.toFixed(4)}, {vehicle.lon.toFixed(4)}
          </dd>
        </div>
      </dl>

      <Gauge label="Batarya" value={vehicle.battery_pct} warn={35} crit={25} />
      <Gauge label="Veri bağı kalitesi" value={vehicle.link_quality} warn={55} crit={40} />

      {!canCommand ? (
        <p className="hint">İzleyici hesabıyla görev gönderemezsin. Komutlar için operatör hesabı gerekir.</p>
      ) : planning ? (
        <div className="planner">
          <p className="planner__hint">
            Haritaya tıklayarak rota noktası ekle. {plan.length}/{MAX_POINTS} nokta.
          </p>
          <div className="actions">
            <button className="btn btn--primary" disabled={busy || plan.length === 0} onClick={sendMission}>
              Görevi gönder
            </button>
            <button className="btn" disabled={plan.length === 0} onClick={onUndoPoint}>
              Son noktayı sil
            </button>
            <button className="btn" disabled={plan.length === 0} onClick={onClearPlan}>
              Temizle
            </button>
            <button className="btn btn--ghost" onClick={onCancelPlan}>
              Vazgeç
            </button>
          </div>
        </div>
      ) : (
        <div className="actions">
          <button className="btn btn--primary" onClick={onStartPlan} disabled={vehicle.status === "charging"}>
            Rota çiz
          </button>
          <button
            className="btn"
            disabled={busy || vehicle.status === "returning" || vehicle.status === "charging"}
            onClick={() => run(() => api.returnToBase(vehicle.id), "Üsse dönüş komutu gönderildi")}
          >
            Üsse döndür
          </button>
        </div>
      )}

      {notice && (
        <p className={`notice notice--${notice.tone}`} role="status">
          {notice.text}
        </p>
      )}

      <CameraView vehicleId={vehicle.id} />
    </section>
  );
}

function Compass({ heading }: { heading: number }) {
  return (
    <svg className="compass" viewBox="0 0 64 64" role="img" aria-label={`Yön ${Math.round(heading)} derece`}>
      <circle cx="32" cy="32" r="29" className="compass__ring" />
      {[0, 90, 180, 270].map((a) => (
        <line key={a} x1="32" y1="5" x2="32" y2="11" className="compass__tick" transform={`rotate(${a} 32 32)`} />
      ))}
      <text x="32" y="20" className="compass__n">
        K
      </text>
      <g style={{ transform: `rotate(${heading}deg)`, transformOrigin: "32px 32px" }} className="compass__needle">
        <path d="M32 12 L37 36 L32 32 L27 36 Z" />
      </g>
    </svg>
  );
}
