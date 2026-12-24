export function needsReview(sources: Record<string, unknown>, key: string) {
  const record = sources?.[key];
  return Boolean(record && typeof record === "object" && "low_confidence" in record && record.low_confidence === true);
}

