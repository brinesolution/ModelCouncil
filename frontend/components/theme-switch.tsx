"use client";

import { useLayoutEffect, useSyncExternalStore } from "react";

import { applyTheme, chooseTheme, currentTheme, watchTheme } from "@/lib/theme";

export function ThemeSwitch() {
  const theme = useSyncExternalStore(watchTheme, currentTheme, () => null);

  // React can drop the attribute that the head script set, so it is put back here.
  useLayoutEffect(() => applyTheme(), []);

  return (
    <button
      type="button"
      role="switch"
      className="themeSwitch"
      aria-checked={theme === "dark"}
      onClick={() => chooseTheme(theme === "dark" ? "light" : "dark")}
    >
      <span>Dark mode</span>
      <i aria-hidden="true" />
    </button>
  );
}
