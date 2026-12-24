export function safeReturnTo(value: string | null | undefined): string {
  const own = "http://own.invalid";
  if (typeof value !== "string" || !value.startsWith("/") || value.startsWith("//") || /[\\\t\r\n]/.test(value)) return "/";
  return URL.canParse(value, own) && new URL(value, own).origin === own ? value : "/";
}

export function localizedReturnTo(value: string | null | undefined, locale: "en" | "fa"): string {
  const target = new URL(safeReturnTo(value), "http://own.invalid");
  const bare = target.pathname.replace(/^\/(?:en|fa)(?=\/|$)/, "") || "/";
  const path = bare.startsWith("//") ? "/" : bare;
  const localized = locale === "fa" ? "/fa" + (path === "/" ? "" : path) : path;
  return localized + target.search + target.hash;
}

export function signInLocale(returnTo: string): "en" | "fa" {
  return /^\/fa(?:[/?#]|$)/.test(returnTo) ? "fa" : "en";
}

export function signInPage(returnTo: string, error?: string): string {
  const query = new URLSearchParams({ ...(error ? { error } : {}), returnTo });
  return `${signInLocale(returnTo) === "fa" ? "/fa" : ""}/signin?${query}`;
}
