import "server-only";
import { cookies } from "next/headers";
import { decodeClaims, ORG_COOKIE, SESSION_COOKIE } from "./session-edge";

export interface SessionUser {
  id: string;
  name: string;
  email: string;
  orgs: string[];
  actor: string;
}

export async function readSession(): Promise<{ token: string | null; org: string | null; user: SessionUser | null }> {
  const jar = await cookies();
  const token = jar.get(SESSION_COOKIE)?.value ?? null;
  const claims = decodeClaims(token);
  const orgs = Array.isArray(claims?.orgs) ? (claims.orgs as string[]) : [];
  const chosen = jar.get(ORG_COOKIE)?.value ?? null;
  const org = chosen && orgs.includes(chosen) ? chosen : (orgs[0] ?? null);
  const user = claims
    ? {
        id: String(claims.sub ?? ""),
        name: String(claims.name ?? ""),
        email: String(claims.email ?? ""),
        orgs,
        actor: String(claims.resana_actor ?? "user"),
      }
    : null;
  return { token, org, user };
}
