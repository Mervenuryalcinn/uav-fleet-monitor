import { useEffect, useState } from "react";
import { api } from "../api";

/** Seçili aracın canlı kamera yayını (MJPEG). Yayın açılırken 60 sn'lik bilet alınır. */
export function CameraView({ vehicleId }: { vehicleId: string }) {
  const [on, setOn] = useState(false);
  const [src, setSrc] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setSrc(null);
    setError(null);
    if (!on) return;
    let cancelled = false;
    api
      .ticket(`camera:${vehicleId}`)
      .then((t) => {
        if (!cancelled) setSrc(`/api/vehicles/${vehicleId}/camera.mjpg?ticket=${encodeURIComponent(t)}`);
      })
      .catch((e: Error) => !cancelled && setError(e.message));
    return () => {
      cancelled = true;
    };
  }, [on, vehicleId]);

  return (
    <section className="camera" aria-label="Kamera">
      <div className="camera__head">
        <h3>Kamera</h3>
        <button className="btn btn--small" onClick={() => setOn((v) => !v)} aria-pressed={on}>
          {on ? "Yayını kapat" : "Yayını aç"}
        </button>
      </div>
      {on && (
        <div className="camera__frame">
          {src && (
            <img
              key={src}
              src={src}
              alt={`${vehicleId} kamera görüntüsü`}
              onError={() => setError("Yayın açılamadı. Eşzamanlı yayın sınırı dolmuş olabilir, biraz sonra tekrar dene.")}
            />
          )}
          {!src && !error && <p className="camera__msg">Yayına bağlanılıyor…</p>}
          {error && <p className="camera__msg camera__msg--error">{error}</p>}
        </div>
      )}
    </section>
  );
}
