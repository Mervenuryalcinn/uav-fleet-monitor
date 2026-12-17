import { useEffect, useState } from "react";
import { api } from "../api";
import { AUDIT_LABEL, type AuditRecord, type LogRecord } from "../types";

const LEVELS = ["Tümü", "INFO", "WARNING", "ERROR"] as const;
type View = "logs" | "audit";
type Status = Record<string, string | number | boolean | null>;

export function LogsPage({ isOperator }: { isOperator: boolean }) {
  const [status, setStatus] = useState<Status | null>(null);
  const [logs, setLogs] = useState<LogRecord[]>([]);
  const [audit, setAudit] = useState<AuditRecord[]>([]);
  const [view, setView] = useState<View>("logs");
  const [level, setLevel] = useState<(typeof LEVELS)[number]>("Tümü");
  const [error, setError] = useState<string | null>(null);
  const [paused, setPaused] = useState(false);

  useEffect(() => {
    if (paused) return;
    const load = async () => {
      try {
        setStatus(await api.status());
        if (isOperator) {
          if (view === "logs") setLogs(await api.logs());
          else setAudit(await api.audit());
        }
        setError(null);
      } catch (e) {
        setError(`Sunucuya ulaşılamadı: ${(e as Error).message}`);
      }
    };
    load();
    const t = window.setInterval(load, 3000);
    return () => window.clearInterval(t);
  }, [paused, view, isOperator]);

  const shown = level === "Tümü" ? logs : logs.filter((l) => l.level === level);

  return (
    <div className="page">
      <header className="page__head">
        <h1>Sistem</h1>
        <p>Servisin anlık durumu{isOperator ? ", log satırları ve denetim kaydı" : ""}. Her 3 saniyede yenilenir.</p>
      </header>

      {status && (
        <dl className="stats">
          <Stat label="Hazırlık" value={status.ready ? "Hazır" : "Sorunlu"} tone={status.ready ? "ok" : "crit"} />
          <Stat label="Yanıt veren kopya" value={String(status.instance)} />
          <Stat
            label="Veritabanı"
            value={status.database === "ok" ? "Erişilebilir" : "Hata"}
            unit={String(status.database_engine || "")}
            tone={status.database === "ok" ? "ok" : "crit"}
          />
          <Stat
            label="Mesaj aracı"
            value={status.bus === "redis" ? "Redis" : "Süreç içi"}
            tone={status.bus_ok ? undefined : "crit"}
          />
          <Stat
            label="Simülatör"
            value={status.simulator === "local" ? "Aynı süreçte" : "Ayrı serviste"}
            unit={status.snapshot_age_s != null ? `${status.snapshot_age_s} sn önce` : ""}
          />
          <Stat label="Canlı bağlantı" value={`${status.ws_clients} istemci`} />
          <Stat label="Kamera yayını" value={`${status.camera_streams} açık`} />
          <Stat label="Atılan mesaj" value={String(status.dropped_messages)} />
        </dl>
      )}

      {error && <p className="notice notice--error">{error}</p>}

      {isOperator ? (
        <>
          <div className="toolbar">
            <div className="segmented" role="tablist" aria-label="Kayıt türü">
              <button role="tab" aria-selected={view === "logs"} onClick={() => setView("logs")}>
                Log kayıtları
              </button>
              <button role="tab" aria-selected={view === "audit"} onClick={() => setView("audit")}>
                Denetim kaydı
              </button>
            </div>
            <div className="toolbar__right">
              {view === "logs" && (
                <div className="segmented" role="radiogroup" aria-label="Seviye filtresi">
                  {LEVELS.map((l) => (
                    <button key={l} role="radio" aria-checked={level === l} onClick={() => setLevel(l)}>
                      {l === "Tümü" ? l : l.charAt(0) + l.slice(1).toLowerCase()}
                    </button>
                  ))}
                </div>
              )}
              <button className="btn" onClick={() => setPaused((p) => !p)}>
                {paused ? "Yenilemeyi sürdür" : "Yenilemeyi duraklat"}
              </button>
            </div>
          </div>

          {view === "logs" ? (
            <div className="logs" role="log">
              {shown.length === 0 ? (
                <p className="empty">Bu seviyede kayıt yok.</p>
              ) : (
                shown.map((l, i) => (
                  <div key={i} className={`log log--${l.level.toLowerCase()}`}>
                    <time>{new Date(l.ts).toLocaleTimeString("tr-TR")}</time>
                    <span className="log__level">{l.level}</span>
                    <span className="log__src">{l.logger}</span>
                    <span className="log__msg">{l.message}</span>
                  </div>
                ))
              )}
            </div>
          ) : audit.length === 0 ? (
            <p className="empty">Henüz denetim kaydı yok.</p>
          ) : (
            <table className="table">
              <thead>
                <tr>
                  <th scope="col">Zaman</th>
                  <th scope="col">Kullanıcı</th>
                  <th scope="col">İşlem</th>
                  <th scope="col">Hedef</th>
                  <th scope="col">Adres</th>
                  <th scope="col">Sonuç</th>
                </tr>
              </thead>
              <tbody>
                {audit.map((a) => (
                  <tr key={a.id}>
                    <td>{new Date(a.ts.endsWith("Z") || a.ts.includes("+") ? a.ts : `${a.ts}Z`).toLocaleString("tr-TR")}</td>
                    <td>{a.username}</td>
                    <td>{AUDIT_LABEL[a.action] ?? a.action}</td>
                    <td className="wrap">{a.target || "—"}</td>
                    <td>{a.ip}</td>
                    <td>
                      <span className={`dot ${a.success ? "dot--ok" : "dot--crit"}`} aria-hidden="true" />
                      {a.success ? "Başarılı" : "Reddedildi"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </>
      ) : (
        <p className="hint">Log ve denetim kayıtlarını yalnızca operatörler görebilir.</p>
      )}
    </div>
  );
}

function Stat({ label, value, unit, tone }: { label: string; value: string; unit?: string; tone?: "ok" | "crit" }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd className={tone}>
        {value} {unit && <small>{unit}</small>}
      </dd>
    </div>
  );
}
