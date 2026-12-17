import { useState, type FormEvent } from "react";
import { api } from "../api";
import type { CheckResult } from "../types";

interface Entry {
  kind: string;
  target: string;
  result: CheckResult | null;
  error?: string;
  at: Date;
}

export function DiagnosticsPage({ canUse }: { canUse: boolean }) {
  const [history, setHistory] = useState<Entry[]>([]);
  const [busy, setBusy] = useState<string | null>(null);

  const run = async (kind: string, target: string, fn: () => Promise<CheckResult>) => {
    setBusy(kind);
    try {
      const result = await fn();
      setHistory((h) => [{ kind, target, result, at: new Date() }, ...h].slice(0, 20));
    } catch (e) {
      setHistory((h) => [{ kind, target, result: null, error: (e as Error).message, at: new Date() }, ...h]);
    } finally {
      setBusy(null);
    }
  };

  const onDns = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const host = String(new FormData(e.currentTarget).get("host")).trim();
    if (host) run("DNS", host, () => api.dns(host));
  };
  const onTcp = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const host = String(f.get("host")).trim();
    const port = Number(f.get("port"));
    if (host && port) run("TCP", `${host}:${port}`, () => api.tcp(host, port));
  };
  const onHttp = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const url = String(new FormData(e.currentTarget).get("url")).trim();
    if (url) run("HTTP", url, () => api.http(url));
  };

  if (!canUse) {
    return (
      <div className="page">
        <header className="page__head">
          <h1>Ağ teşhis</h1>
          <p>
            Bu araçlar sunucunun ağından istek attığı için yalnızca operatörlere açık. Her kullanım denetim kaydına
            yazılır.
          </p>
        </header>
      </div>
    );
  }

  return (
    <div className="page">
      <header className="page__head">
        <h1>Ağ teşhis</h1>
        <p>
          Bir servise ulaşılamıyorsa sırayla dene: isim çözülüyor mu, port açık mı, uygulama yanıt veriyor mu. İstekler
          tarayıcıdan değil sunucudan atılır, yani sunucunun gördüğü ağı test edersin. Her test denetim kaydına yazılır.
        </p>
      </header>

      <div className="checks">
        <form className="check" onSubmit={onDns}>
          <h2>1. İsim çözümleme</h2>
          <label>
            Alan adı
            <input name="host" defaultValue="localhost" autoComplete="off" spellCheck={false} />
          </label>
          <button className="btn btn--primary" disabled={busy !== null}>
            {busy === "DNS" ? "Çözümleniyor…" : "Çözümle"}
          </button>
        </form>

        <form className="check" onSubmit={onTcp}>
          <h2>2. Port erişimi</h2>
          <div className="check__row">
            <label>
              Sunucu
              <input name="host" defaultValue="127.0.0.1" autoComplete="off" spellCheck={false} />
            </label>
            <label className="check__port">
              Port
              <input name="port" type="number" min={1} max={65535} defaultValue={8000} />
            </label>
          </div>
          <button className="btn btn--primary" disabled={busy !== null}>
            {busy === "TCP" ? "Bağlanılıyor…" : "Portu dene"}
          </button>
        </form>

        <form className="check" onSubmit={onHttp}>
          <h2>3. Uygulama yanıtı</h2>
          <label>
            Adres
            <input name="url" defaultValue="http://127.0.0.1:8000/api/health" autoComplete="off" spellCheck={false} />
          </label>
          <button className="btn btn--primary" disabled={busy !== null}>
            {busy === "HTTP" ? "İstek atılıyor…" : "İstek at"}
          </button>
        </form>
      </div>

      <section aria-labelledby="results-title">
        <h2 id="results-title" className="section-title">
          Sonuçlar
        </h2>
        {history.length === 0 ? (
          <p className="empty">Henüz kontrol yapılmadı. Yukarıdan bir test başlat.</p>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th scope="col">Saat</th>
                <th scope="col">Test</th>
                <th scope="col">Hedef</th>
                <th scope="col">Sonuç</th>
                <th scope="col" className="num">
                  Süre
                </th>
              </tr>
            </thead>
            <tbody>
              {history.map((h, i) => (
                <tr key={i}>
                  <td>{h.at.toLocaleTimeString("tr-TR")}</td>
                  <td>{h.kind}</td>
                  <td className="wrap">{h.target}</td>
                  <td>
                    <span className={`dot ${h.result?.ok ? "dot--ok" : "dot--crit"}`} aria-hidden="true" />
                    {h.error ?? h.result?.detail}
                    {Array.isArray(h.result?.data) && <span className="muted"> ({(h.result!.data as string[]).join(", ")})</span>}
                  </td>
                  <td className="num">{h.result?.latency_ms != null ? `${h.result.latency_ms} ms` : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}
