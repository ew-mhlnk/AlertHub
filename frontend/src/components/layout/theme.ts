// Светлая или тёмная тема: выбор хранится в браузере, по умолчанию — как в системе.
const KEY = "alerthub-theme";

export function isDark(): boolean {
  return document.documentElement.classList.contains("dark");
}

function savedTheme(): string | null {
  try {
    return window.localStorage.getItem(KEY);
  } catch {
    return null;
  }
}

export function applySavedTheme(): void {
  const saved = savedTheme();
  const prefersDark = window.matchMedia?.("(prefers-color-scheme: dark)").matches ?? false;
  document.documentElement.classList.toggle("dark", saved === null ? prefersDark : saved === "dark");
}

export function toggleTheme(): void {
  const dark = !isDark();
  document.documentElement.classList.toggle("dark", dark);
  try {
    window.localStorage.setItem(KEY, dark ? "dark" : "light");
  } catch {
    // Без хранилища тема просто не запомнится.
  }
}
