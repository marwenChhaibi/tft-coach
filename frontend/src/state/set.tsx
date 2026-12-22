// The set filter lives in the URL (?set=19), so every screen and every shared link agrees on it.
// No ?set= means the newest set. Every API call names its set, "all" included: the API reads a
// missing set as the newest one, not as all sets.
import { createContext, useContext, type ReactNode } from "react";
import { Link, useLocation, useSearchParams, type LinkProps } from "react-router-dom";
import { apiPath, useApi } from "../api/client";
import type { SetInfo } from "../api/types";

export const ALL = "all";

export const setParam = (s: SetInfo) => String(s.set);

interface SetsState {
  sets: SetInfo[] | undefined;
  error?: Error;
}

const SetsContext = createContext<SetsState>({ sets: undefined });

export function SetsProvider({ children }: { children: ReactNode }) {
  const s = useApi<SetInfo[]>("/api/sets");
  return <SetsContext.Provider value={{ sets: s.data ?? (s.error ? [] : undefined), error: s.error }}>{children}</SetsContext.Provider>;
}

export function useSet() {
  const { sets, error } = useContext(SetsContext);
  const [params, setParams] = useSearchParams();
  const raw = params.get("set");
  // Wait for the list before choosing the default, so the first fetch is already the right one.
  const value: string | null = raw ?? (sets === undefined ? null : sets.length ? setParam(sets[0]) : ALL);
  const info = sets?.find((s) => setParam(s) === value);
  const label = value === ALL ? "All sets" : info?.label ?? (value ? `Set ${value}` : "");
  const choose = (v: string) => {
    const next = new URLSearchParams(params);
    next.set("set", v);
    setParams(next);
  };
  /** API path with the chosen set added, or null while the default is not known yet. */
  const path = (base: string, extra: Record<string, string | number | null | undefined> = {}) =>
    value == null ? null : apiPath(base, { set: value, ...extra });
  return { sets, error, value, label, info, choose, path };
}

/** Query string carrying the set and the ?mock switch to another page. */
export function useCarry(): string {
  const loc = useLocation();
  const p = new URLSearchParams(loc.search);
  const keep = new URLSearchParams();
  for (const k of ["set", "mock"]) { const v = p.get(k); if (v) keep.set(k, v); }
  const s = keep.toString();
  return s ? `?${s}` : "";
}

/** A Link that keeps the set and ?mock in the URL. `to` may have its own query. */
export function QLink({ to, ...rest }: Omit<LinkProps, "to"> & { to: string }) {
  const carry = useCarry();
  return <Link to={`${to}${to.includes("?") ? carry.replace("?", "&") : carry}`} {...rest} />;
}
