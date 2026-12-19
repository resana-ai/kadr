import type { Failure, Request } from "../shared/messages";
import { isFailure } from "../shared/messages";

export async function ask<T>(message: Request): Promise<T> {
  let answer: T | Failure | undefined;
  try {
    answer = (await chrome.runtime.sendMessage(message)) as T | Failure | undefined;
  } catch {
    throw new Error("The Resana extension was reloaded; refresh this page");
  }
  if (isFailure(answer)) throw Object.assign(new Error(answer.error), { status: answer.status, code: answer.code });
  return answer as T;
}

export function tell(message: Request): void {
  void chrome.runtime.sendMessage(message).catch(() => undefined);
}
