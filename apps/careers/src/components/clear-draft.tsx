"use client";

import { useEffect } from "react";
import { clearDraft } from "@/hooks/use-draft";

export function ClearDraft({ id }: { id: string }) {
  useEffect(() => clearDraft(id), [id]);
  return null;
}
