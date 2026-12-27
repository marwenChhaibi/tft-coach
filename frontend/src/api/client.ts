// One fetch path for every screen. When the backend is not up (or ?mock=1 is in the URL) the app
// falls back to the bundled sample data, loaded on demand so it never weighs on the live build.
import { useEffect, useRef, useState } from "react";

export type Mode = "live" | "mock";

let modePromise: Promise<Mode> | null = null;

function wantsMock(): boolean {
  try {
    return new URLSearchParams(window.location.search).get("mock") === "1";
  } catch {
    return false;
  }
}

export function dataMode(): Promise<Mode> {
  if (!modePromise) {
    modePromise = wantsMock()
      ? Promise.resolve("mock")
      : fetch("/api/health", { headers: { Accept: "application/json" } })
          .then(async (r) => {
            if (!r.ok) return "mock" as Mode;
            // A dev server without the backend answers index.html with 200: only JSON counts.
            const type = r.headers.get("content-type") ?? "";
            if (!type.includes("json")) return "mock" as Mode;
            await r.json();
            return "live" as Mode;
          })
          .catch(() => "mock" as Mode);
  }
  return modePromise;
}

/** For tests: forget the detected mode. */
export function resetMode(mode?: Mode) {
  modePromise = mode ? Promise.resolve(mode) : null;
}

export class NotFound extends Error {}

export async function getJson<T>(path: string): Promise<T> {
  const mode = await dataMode();
  if (mode === "mock") {
    const { route } = await import("../mocks/build");
    const body = route(path);
    if (body === undefined) throw new NotFound(`No sample data for ${path}`);
    return structuredClone(body) as T;
  }
  const r = await fetch(path, { headers: { Accept: "application/json" } });
  if (r.status === 404) throw new NotFound(`Not found: ${path}`);
  if (!r.ok) throw new Error(`${r.status} ${r.statusText} for ${path}`);
  return (await r.json()) as T;
}

/** The one thing the app writes: the notes after a game. Sample data is never saved. */
export async function putJson(path: string, body: unknown): Promise<void> {
  if ((await dataMode()) === "mock") return;
  const r = await fetch(path, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!r.ok) throw new Error(`${r.status} ${r.statusText} for ${path}`);
}

export interface ApiState<T> {
  data: T | undefined;
  error: Error | undefined;
  loading: boolean;
}

/** Fetch `path` (null = wait). Keeps the previous data on screen while a new path loads. */
export function useApi<T>(path: string | null): ApiState<T> {
  const [state, setState] = useState<ApiState<T>>({ data: undefined, error: undefined, loading: path != null });
  const latest = useRef(path);
  useEffect(() => {
    latest.current = path;
    if (path == null) return;
    setState((s) => ({ ...s, loading: true, error: undefined }));
    getJson<T>(path).then(
      (data) => latest.current === path && setState({ data, error: undefined, loading: false }),
      (error: Error) => latest.current === path && setState({ data: undefined, error, loading: false }),
    );
  }, [path]);
  return state;
}

export function useMode(): Mode | undefined {
  const [mode, setMode] = useState<Mode>();
  useEffect(() => {
    dataMode().then(setMode);
  }, []);
  return mode;
}

/** Build an API path with optional query values (undefined/null are left out). */
export function apiPath(base: string, q: Record<string, string | number | null | undefined> = {}): string {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(q)) if (v != null && v !== "") p.set(k, String(v));
  const s = p.toString();
  return s ? `${base}?${s}` : base;
}
