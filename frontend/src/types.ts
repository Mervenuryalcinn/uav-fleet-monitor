export type Status = "idle" | "patrol" | "mission" | "returning" | "charging";
export type Level = "info" | "warning" | "critical";

export interface Vehicle {
  id: string;
  name: string;
  model: string;
  lat: number;
  lon: number;
  alt_m: number;
  speed_kmh: number;
  heading_deg: number;
  battery_pct: number;
  link_quality: number;
  status: Status;
  waypoints: [number, number][];
  home: [number, number];
}

export interface FleetEvent {
  id?: number;
  ts: string;
  vehicle_id: string | null;
  level: Level;
  code: string;
  message: string;
}

export interface TelemetryPoint {
  ts: string;
  lat: number;
  lon: number;
  alt_m: number;
  speed_kmh: number;
  battery_pct: number;
  link_quality: number;
  status: Status;
}

export interface CheckResult {
  ok: boolean;
  latency_ms: number | null;
  detail: string;
  data: unknown;
}

export interface LogRecord {
  ts: string;
  level: string;
  logger: string;
  message: string;
}

export const STATUS_LABEL: Record<Status, string> = {
  idle: "Beklemede",
  patrol: "Devriye",
  mission: "Görevde",
  returning: "Üsse dönüyor",
  charging: "Şarjda",
};

export interface AuditRecord {
  id: number;
  ts: string;
  username: string;
  action: string;
  target: string;
  ip: string;
  success: boolean;
}

export const AUDIT_LABEL: Record<string, string> = {
  login: "Giriş",
  mission: "Görev gönderme",
  rtl: "Üsse döndürme",
  camera_open: "Kamera açma",
  diag_dns: "DNS testi",
  diag_tcp: "Port testi",
  diag_http: "HTTP testi",
};
