"use client";

import { Moon, Sun } from "lucide-react";
import { useTranslations } from "next-intl";
import { useSyncExternalStore } from "react";

type Theme = "light" | "dark";

function subscribe(onChange: () => void): () => void {
  const observer = new MutationObserver(onChange);
  observer.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  return () => observer.disconnect();
}

function current(): Theme {
  return document.documentElement.dataset.theme === "dark" ? "dark" : "light";
}

export function ThemeToggle() {
  const t = useTranslations("shell");
  const theme = useSyncExternalStore<Theme | null>(subscribe, current, () => null);

  function toggle() {
    const next: Theme = theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    try {
      localStorage.setItem("kadr-theme", next);
    } catch {
      return;
    }
  }

  return (
    <button
      type="button"
      onClick={toggle}
      aria-label={theme === "dark" ? t("lightMode") : t("darkMode")}
      className="grid size-10 place-items-center rounded-full text-muted transition-colors hover:bg-fg/5 hover:text-fg"
    >
      {theme === "dark" ? (
        <Sun className="size-5" strokeWidth={1.75} aria-hidden />
      ) : (
        <Moon className="size-5" strokeWidth={1.75} aria-hidden />
      )}
    </button>
  );
}
