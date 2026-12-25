export type Theme = "light" | "dark";

export const THEME_KEY = "modelcouncil:theme";
const CHANGED = "modelcouncil:theme-changed";

/** Runs in the page head, before anything is drawn, so the page never flashes. */
export const THEME_SCRIPT = `(function(){var t=null;try{t=localStorage.getItem("${THEME_KEY}")}catch(e){}if(t!=="dark"&&t!=="light"){t=matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light"}document.documentElement.dataset.theme=t})()`;

function wanted(): Theme {
  let saved: string | null = null;
  try {
    saved = window.localStorage.getItem(THEME_KEY);
  } catch {
    // Storage is blocked, so the system setting decides.
  }
  if (saved === "dark" || saved === "light") return saved;
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

export function applyTheme(): void {
  document.documentElement.dataset.theme = wanted();
  window.dispatchEvent(new Event(CHANGED));
}

export function chooseTheme(theme: Theme): void {
  try {
    window.localStorage.setItem(THEME_KEY, theme);
  } catch {
    // The choice then lasts until the page is reloaded.
  }
  document.documentElement.dataset.theme = theme;
  window.dispatchEvent(new Event(CHANGED));
}

export function currentTheme(): Theme {
  return document.documentElement.dataset.theme === "dark" ? "dark" : "light";
}

export function watchTheme(onChange: () => void): () => void {
  const system = window.matchMedia("(prefers-color-scheme: dark)");
  window.addEventListener(CHANGED, onChange);
  window.addEventListener("storage", applyTheme);
  system.addEventListener("change", applyTheme);
  return () => {
    window.removeEventListener(CHANGED, onChange);
    window.removeEventListener("storage", applyTheme);
    system.removeEventListener("change", applyTheme);
  };
}
