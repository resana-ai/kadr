import bundled from "./adapters.json";
import type { Adapters, ProviderMeta } from "./types";

export const BUILT_IN = bundled as unknown as Adapters;

export function merged(remote: Partial<Adapters> | null | undefined): Adapters {
  if (!remote) return BUILT_IN;
  const providers: Record<string, ProviderMeta> = {};
  for (const [id, meta] of Object.entries(BUILT_IN.providers)) {
    const update = remote.providers?.[id];
    providers[id] = update ? { ...meta, ...update, hosts: meta.hosts } : meta;
  }
  const list = (key: "submit" | "remove" | "confirm" | "sign_in" | "next" | "entry" | "job_category") => [...new Set([...(remote[key] ?? []), ...BUILT_IN[key]])];
  const fields: Record<string, string[]> = {};
  for (const key of new Set([...Object.keys(BUILT_IN.fields), ...Object.keys(remote.fields ?? {})])) {
    fields[key] = [...new Set([...(remote.fields?.[key] ?? []), ...(BUILT_IN.fields[key] ?? [])])];
  }
  const choices: Record<string, Record<string, string[]>> = {};
  for (const field of new Set([...Object.keys(BUILT_IN.choices), ...Object.keys(remote.choices ?? {})])) {
    const mine = BUILT_IN.choices[field] ?? {};
    const theirs = remote.choices?.[field] ?? {};
    choices[field] = {};
    for (const value of new Set([...Object.keys(mine), ...Object.keys(theirs)])) {
      choices[field][value] = [...new Set([...(theirs[value] ?? []), ...(mine[value] ?? [])])];
    }
  }
  return {
    version: Math.max(remote.version ?? 0, BUILT_IN.version),
    providers,
    fields,
    choices,
    submit: list("submit"),
    remove: list("remove"),
    confirm: list("confirm"),
    sign_in: list("sign_in"),
    next: list("next"),
    entry: list("entry"),
    job_category: list("job_category"),
    sites: remote.sites ?? {},
  };
}

export function providerFor(host: string, adapters: Adapters = BUILT_IN): string | null {
  const name = host.toLowerCase().replace(/^www\./, "");
  for (const [id, meta] of Object.entries(adapters.providers)) {
    if (meta.hosts.some((known) => name === known || name.endsWith(`.${known}`))) return id;
  }
  return null;
}
