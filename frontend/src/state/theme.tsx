// Light / dark / follow the OS. The choice is stored and set as data-theme on <html>, which beats
// the OS setting in styles.css. index.html applies it before first paint.
import { useEffect, useState } from "react";

export type Theme = "auto" | "light" | "dark";

function read(): Theme {
  try {
    const t = localStorage.getItem("theme");
    return t === "light" || t === "dark" ? t : "auto";
  } catch {
    return "auto";
  }
}

export function useTheme() {
  const [theme, setTheme] = useState<Theme>(read);
  useEffect(() => {
    const el = document.documentElement;
    if (theme === "auto") delete el.dataset.theme;
    else el.dataset.theme = theme;
    try {
      if (theme === "auto") localStorage.removeItem("theme");
      else localStorage.setItem("theme", theme);
    } catch {
      /* storage blocked: the choice lasts for this page only */
    }
  }, [theme]);
  return [theme, setTheme] as const;
}

export function ThemeToggle() {
  const [theme, setTheme] = useTheme();
  const opts: { v: Theme; label: string; icon: string }[] = [
    { v: "auto", label: "Follow system", icon: "◐" },
    { v: "light", label: "Light", icon: "☀" },
    { v: "dark", label: "Dark", icon: "☾" },
  ];
  return (
    <div className="seg theme" role="group" aria-label="Theme">
      {opts.map((o) => (
        <button key={o.v} type="button" aria-pressed={theme === o.v} title={o.label} aria-label={o.label} onClick={() => setTheme(o.v)}>
          <span aria-hidden="true">{o.icon}</span>
        </button>
      ))}
    </div>
  );
}
