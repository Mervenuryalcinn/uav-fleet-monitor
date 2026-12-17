import { useSyncExternalStore } from "react";

export type Role = "operator" | "viewer";
export interface Session {
  token: string;
  username: string;
  role: Role;
  expiresAt: number;
}

const KEY = "fleet.session";
let session: Session | null = load();
const listeners = new Set<() => void>();

function load(): Session | null {
  try {
    const raw = localStorage.getItem(KEY);
    if (!raw) return null;
    const s = JSON.parse(raw) as Session;
    return s.expiresAt > Date.now() ? s : null;
  } catch {
    return null;
  }
}

function set(next: Session | null) {
  session = next;
  try {
    if (next) localStorage.setItem(KEY, JSON.stringify(next));
    else localStorage.removeItem(KEY);
  } catch {
    /* depolama kapalıysa oturum yalnızca bu sekmede yaşar */
  }
  listeners.forEach((l) => l());
}

export const auth = {
  get: () => session,
  token: () => session?.token ?? null,
  start: (s: Session) => set(s),
  end: () => set(null),
  subscribe: (l: () => void) => {
    listeners.add(l);
    return () => listeners.delete(l);
  },
};

export function useSession() {
  return useSyncExternalStore(auth.subscribe, auth.get);
}

export const ROLE_LABEL: Record<Role, string> = { operator: "Operatör", viewer: "İzleyici" };
