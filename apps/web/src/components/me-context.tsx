"use client";

import { createContext, type ReactNode, useContext } from "react";
import type { Me } from "@/lib/types";
import { QueryScope } from "./providers";

const MeContext = createContext<Me | null>(null);

export function MeProvider({ me, children }: { me: Me; children: ReactNode }) {
  const key = JSON.stringify([
    me.user.id, me.org.id, me.user.actor_type, me.role, Object.entries(me.capabilities).sort(),
  ]);
  return (
    <MeContext value={me}>
      <QueryScope key={key}>{children}</QueryScope>
    </MeContext>
  );
}

export function useMe(): Me {
  const me = useContext(MeContext);
  if (!me) throw new Error("useMe must be used inside <MeProvider>");
  return me;
}

export function useCan(action: string): boolean {
  const me = useMe();
  const scope = me.capabilities[action];
  return scope !== undefined && scope !== "none";
}

export function CanCreateJob({ children }: { children: ReactNode }) {
  return useCan("job.create_draft") ? children : null;
}
