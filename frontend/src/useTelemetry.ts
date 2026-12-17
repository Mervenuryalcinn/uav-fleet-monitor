import { useEffect, useRef, useState } from "react";
import { api } from "./api";
import type { FleetEvent, Vehicle } from "./types";

export type LinkState = "connecting" | "open" | "closed";

const MAX_EVENTS = 60;

/**
 * Önce kısa ömürlü bilet alıp telemetri WebSocket'ine bağlanır; bağlantı koparsa üstel geri çekilme
 * (1s, 2s, 4s ... en fazla 15s) ile yeniden dener. Her 5 sn'de ping atıp
 * gidiş-dönüş gecikmesini ölçer.
 */
export function useTelemetry() {
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [events, setEvents] = useState<FleetEvent[]>([]);
  const [link, setLink] = useState<LinkState>("connecting");
  const [rttMs, setRttMs] = useState<number | null>(null);
  const [lastUpdate, setLastUpdate] = useState<number | null>(null);
  const retry = useRef(0);

  useEffect(() => {
    let ws: WebSocket | null = null;
    let pingTimer: number | undefined;
    let reconnectTimer: number | undefined;
    let disposed = false;

    api.events(30).then(setEvents).catch(() => undefined);

    const scheduleReconnect = () => {
      if (disposed) return;
      setLink("closed");
      const delay = Math.min(15000, 1000 * 2 ** retry.current++);
      reconnectTimer = window.setTimeout(connect, delay);
    };

    const connect = async () => {
      setLink("connecting");
      // WebSocket başlık taşıyamaz: oturum belirteci yerine 60 sn'lik bilet kullanılır
      let ticket: string;
      try {
        ticket = await api.ticket("ws");
      } catch {
        scheduleReconnect();
        return;
      }
      if (disposed) return;
      const proto = location.protocol === "https:" ? "wss" : "ws";
      ws = new WebSocket(`${proto}://${location.host}/ws/telemetry?ticket=${encodeURIComponent(ticket)}`);

      ws.onopen = () => {
        retry.current = 0;
        setLink("open");
        pingTimer = window.setInterval(() => {
          ws?.send(JSON.stringify({ type: "ping", t: performance.now() }));
        }, 5000);
      };

      ws.onmessage = (e) => {
        const msg = JSON.parse(e.data);
        if (msg.type === "telemetry") {
          setVehicles(msg.vehicles);
          setLastUpdate(Date.now());
        } else if (msg.type === "event") {
          setEvents((prev) => [msg.event, ...prev].slice(0, MAX_EVENTS));
        } else if (msg.type === "pong") {
          setRttMs(Math.round(performance.now() - msg.t));
        }
      };

      ws.onclose = () => {
        window.clearInterval(pingTimer);
        scheduleReconnect();
      };
    };

    connect();
    return () => {
      disposed = true;
      window.clearInterval(pingTimer);
      window.clearTimeout(reconnectTimer);
      ws?.close();
    };
  }, []);

  return { vehicles, events, link, rttMs, lastUpdate };
}
