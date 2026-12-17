import { useEffect, useRef, useState } from "react";
import { api } from "./api";
import { auth, ROLE_LABEL, useSession } from "./auth";
import { DiagnosticsPage } from "./components/DiagnosticsPage";
import { EventFeed } from "./components/EventFeed";
import { FleetList } from "./components/FleetList";
import { LoginPage } from "./components/LoginPage";
import { LogsPage } from "./components/LogsPage";
import { MapView } from "./components/MapView";
import { VehiclePanel } from "./components/VehiclePanel";
import { useTelemetry, type LinkState } from "./useTelemetry";

type Tab = "map" | "diag" | "logs";
const TRAIL_LEN = 240;
const DEFAULT_CENTER: [number, number] = [39.952, 32.854];

export default function App() {
  const session = useSession();
  // Oturum değişince (çıkış/yeni giriş) panel sıfırdan kurulur
  return session ? <Console key={session.token} /> : <LoginPage />;
}

function Console() {
  const session = useSession()!;
  const isOperator = session.role === "operator";
  const { vehicles, events, link, rttMs } = useTelemetry();
  const [tab, setTab] = useState<Tab>("map");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [planning, setPlanning] = useState(false);
  const [plan, setPlan] = useState<[number, number][]>([]);
  const trails = useRef<Record<string, [number, number][]>>({});

  // Her telemetri mesajında iz (trail) tamponunu güncelle
  for (const v of vehicles) {
    const t = (trails.current[v.id] ??= []);
    const last = t[t.length - 1];
    if (!last || last[0] !== v.lat || last[1] !== v.lon) {
      t.push([v.lat, v.lon]);
      if (t.length > TRAIL_LEN) t.shift();
    }
  }

  // Araç seçilince geçmiş izi veritabanından doldur
  useEffect(() => {
    if (!selectedId) return;
    api
      .history(selectedId, 10)
      .then((rows) => {
        const past = rows.map((r) => [r.lat, r.lon] as [number, number]);
        trails.current[selectedId] = [...past, ...(trails.current[selectedId] ?? [])].slice(-TRAIL_LEN);
      })
      .catch(() => undefined);
  }, [selectedId]);

  const select = (id: string) => {
    if (id !== selectedId) {
      setPlanning(false);
      setPlan([]);
    }
    setSelectedId(id);
    setTab("map");
  };

  const selected = vehicles.find((v) => v.id === selectedId);
  const center = vehicles[0]?.home ?? DEFAULT_CENTER;

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <svg viewBox="0 0 24 24" aria-hidden="true" className="brand__mark">
            <path d="M12 2 L19 21 L12 16.5 L5 21 Z" />
          </svg>
          <span>Filo İzleme</span>
        </div>
        <nav className="tabs" aria-label="Bölümler">
          {(
            [
              ["map", "Harita"],
              ["diag", "Ağ teşhis"],
              ["logs", "Sistem"],
            ] as const
          ).map(([id, label]) => (
            <button key={id} className="tabs__btn" aria-current={tab === id ? "page" : undefined} onClick={() => setTab(id)}>
              {label}
            </button>
          ))}
        </nav>
        <LinkBadge link={link} rttMs={rttMs} />
        <div className="user">
          <span>
            {session.username} <span className="muted">{ROLE_LABEL[session.role]}</span>
          </span>
          <button className="btn btn--small btn--ghost" onClick={auth.end}>
            Çıkış
          </button>
        </div>
      </header>

      {tab === "map" && (
        <main className="ops">
          <aside className="ops__fleet" aria-label="Filo">
            <h2 className="ops__heading">
              Filo <span className="muted">{vehicles.length} araç</span>
            </h2>
            <FleetList vehicles={vehicles} selectedId={selectedId} onSelect={select} />
          </aside>
          <div className="ops__map">
            <MapView
              vehicles={vehicles}
              trails={trails.current}
              selectedId={selectedId}
              onSelect={select}
              planning={planning}
              plan={plan}
              onAddPoint={(p) => setPlan((prev) => (prev.length < 20 ? [...prev, p] : prev))}
              center={center}
            />
            {planning && <div className="map-banner">Rota modu açık: haritaya tıklayarak nokta ekle.</div>}
          </div>
          <aside className="ops__side" aria-label="Seçili araç">
            <VehiclePanel
              vehicle={selected}
              planning={planning}
              plan={plan}
              onStartPlan={() => setPlanning(true)}
              onCancelPlan={() => {
                setPlanning(false);
                setPlan([]);
              }}
              onClearPlan={() => setPlan([])}
              onUndoPoint={() => setPlan((p) => p.slice(0, -1))}
              canCommand={isOperator}
            />
            <EventFeed events={events} onSelect={select} />
          </aside>
        </main>
      )}
      {tab === "diag" && <DiagnosticsPage canUse={isOperator} />}
      {tab === "logs" && <LogsPage isOperator={isOperator} />}
    </div>
  );
}

function LinkBadge({ link, rttMs }: { link: LinkState; rttMs: number | null }) {
  const text =
    link === "open"
      ? `Canlı${rttMs != null ? `, ${rttMs} ms` : ""}`
      : link === "connecting"
        ? "Bağlanıyor"
        : "Bağlantı koptu, yeniden deneniyor";
  return (
    <div className={`link link--${link}`} role="status">
      <span className="link__dot" aria-hidden="true" />
      {text}
    </div>
  );
}
