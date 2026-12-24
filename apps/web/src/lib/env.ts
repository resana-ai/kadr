import "server-only";

export const env = {
  apiUrl: (process.env.KADR_API_INTERNAL_URL ?? "http://localhost:8000").replace(/\/$/, ""),
  careersUrl: (process.env.CAREERS_PUBLIC_URL ?? "http://localhost:3100").replace(/\/$/, ""),
  issuerUrl: (process.env.OIDC_ISSUER ?? "http://localhost:8080").replace(/\/$/, ""),
  platformUrl: (process.env.PLATFORM_INTERNAL_URL ?? process.env.OIDC_INTERNAL_URL ?? "http://localhost:8080").replace(/\/$/, ""),
};
