"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/browser";
import type { Application, Note, Screening, Votes } from "@/lib/types";

export function useApplication(id: string | null) {
  const enabled = Boolean(id);
  const app = useQuery({ queryKey: ["application", id], queryFn: () => api<Application>(`/v1/applications/${id}`), enabled });
  const screening = useQuery({ queryKey: ["screening", id], queryFn: () => api<Screening>(`/v1/applications/${id}/screening`), enabled });
  const notes = useQuery({ queryKey: ["notes", id], queryFn: () => api<{ items: Note[] }>(`/v1/applications/${id}/notes`), enabled });
  const votes = useQuery({ queryKey: ["votes", id], queryFn: () => api<Votes>(`/v1/applications/${id}/votes`), enabled });
  return { app, screening, notes, votes };
}

export function useRefreshApplication() {
  const client = useQueryClient();
  return async (id: string, jobId?: string) => {
    await Promise.all([
      client.invalidateQueries({ queryKey: ["application", id] }),
      client.invalidateQueries({ queryKey: ["screening", id] }),
      client.invalidateQueries({ queryKey: ["notes", id] }),
      client.invalidateQueries({ queryKey: ["votes", id] }),
      client.invalidateQueries({ queryKey: ["activity", id] }),
      jobId ? client.invalidateQueries({ queryKey: ["board", jobId] }) : Promise.resolve(),
    ]);
  };
}
