import type { FleetEvent } from "../types";

const time = (iso: string) =>
  new Date(iso.endsWith("Z") || iso.includes("+") ? iso : `${iso}Z`).toLocaleTimeString("tr-TR", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });

export function EventFeed({ events, onSelect }: { events: FleetEvent[]; onSelect: (id: string) => void }) {
  return (
    <section className="feed" aria-labelledby="feed-title">
      <h2 id="feed-title" className="feed__title">
        Olay akışı
      </h2>
      {events.length === 0 ? (
        <p className="empty">Henüz olay yok. Batarya düşüşü, bağlantı kaybı ve görev değişiklikleri burada görünür.</p>
      ) : (
        <ol className="feed__list" aria-live="polite">
          {events.map((e, i) => (
            <li key={e.id ?? `${e.ts}-${i}`} className={`feed__item feed__item--${e.level}`}>
              <time dateTime={e.ts}>{time(e.ts)}</time>
              {e.vehicle_id ? (
                <button className="linklike" onClick={() => onSelect(e.vehicle_id!)}>
                  {e.message}
                </button>
              ) : (
                <span>{e.message}</span>
              )}
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
