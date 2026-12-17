import { auth, type Role } from "./auth";
import type { AuditRecord, CheckResult, FleetEvent, LogRecord, TelemetryPoint, Vehicle } from "./types";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const token = auth.token();
  const res = await fetch(path, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...init?.headers,
    },
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") detail = body.detail;
      else if (Array.isArray(body.detail)) detail = body.detail.map((d: { msg: string }) => d.msg).join(", ");
    } catch {
      /* gövde JSON değil */
    }
    // Oturum geçersizse giriş ekranına dön (giriş isteğinin kendisi hariç)
    if (res.status === 401 && path !== "/api/auth/login") auth.end();
    throw new ApiError(res.status, detail);
  }
  return res.json() as Promise<T>;
}

const post = <T>(path: string, body: unknown) => request<T>(path, { method: "POST", body: JSON.stringify(body) });

interface LoginOut {
  access_token: string;
  expires_in: number;
  username: string;
  role: Role;
}

export const api = {
  login: async (username: string, password: string) => {
    const r = await post<LoginOut>("/api/auth/login", { username, password });
    auth.start({
      token: r.access_token,
      username: r.username,
      role: r.role,
      expiresAt: Date.now() + r.expires_in * 1000,
    });
  },
  ticket: (scope: string) => post<{ ticket: string }>("/api/auth/ticket", { scope }).then((r) => r.ticket),
  vehicles: () => request<Vehicle[]>("/api/vehicles"),
  history: (id: string, minutes = 15) => request<TelemetryPoint[]>(`/api/vehicles/${id}/history?minutes=${minutes}`),
  events: (limit = 30) => request<FleetEvent[]>(`/api/events?limit=${limit}`),
  sendMission: (id: string, waypoints: [number, number][]) =>
    post(`/api/vehicles/${id}/mission`, { waypoints: waypoints.map(([lat, lon]) => ({ lat, lon })) }),
  returnToBase: (id: string) => post(`/api/vehicles/${id}/rtl`, {}),
  status: () => request<Record<string, string | number | boolean | null>>("/api/system/status"),
  logs: (limit = 150) => request<LogRecord[]>(`/api/system/logs?limit=${limit}`),
  audit: (limit = 100) => request<AuditRecord[]>(`/api/audit?limit=${limit}`),
  tcp: (host: string, port: number) => post<CheckResult>("/api/diagnostics/tcp", { host, port }),
  dns: (hostname: string) => post<CheckResult>("/api/diagnostics/dns", { hostname }),
  http: (url: string) => post<CheckResult>("/api/diagnostics/http", { url }),
};
