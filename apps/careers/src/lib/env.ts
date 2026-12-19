import "server-only";

function list(value: string | undefined, fallback: string[]): string[] {
  const items = (value ?? "")
    .split(",")
    .map((item) => item.trim().toLowerCase())
    .filter(Boolean);
  return items.length ? items : fallback;
}

export const env = {
  apiUrl: (process.env.KADR_API_INTERNAL_URL ?? "http://localhost:8000").replace(/\/$/, ""),
  publicUrl: (process.env.CAREERS_PUBLIC_URL ?? "http://localhost:3100").replace(/\/$/, ""),
  primaryHosts: list(process.env.CAREERS_PRIMARY_HOSTS, ["localhost:3100", "localhost", "127.0.0.1:3100"]),
  uploadOrigins: list(process.env.CAREERS_UPLOAD_ORIGINS, ["http://localhost:8080", "http://127.0.0.1:8080"]),
  revalidateSecret: process.env.CAREERS_REVALIDATE_SECRET ?? "",
  revalidateSeconds: Number(process.env.CAREERS_REVALIDATE_SECONDS ?? 300),
};
