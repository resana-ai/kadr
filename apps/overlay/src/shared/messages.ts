import type { Adapters, AssistAnswer, Me, Task, TaskResult, ToolOutcome } from "./types";

export interface RunningTask {
  id: string;
  tabId: number;
  phase: "open" | "working" | "submitted";
  startedAt: number;
  before?: string;
  filled?: string[];
  task: Task;
}

export interface PairRequest {
  core: string;
  code: string;
  origin: string;
  at: number;
}

export interface State {
  paired: boolean;
  core: string | null;
  me: Me | null;
  adapters: Adapters;
  tasks: Task[];
  running: RunningTask | null;
  settings: Settings;
}

export interface Settings {
  autoRun: boolean;
  autoSubmit: boolean;
}

export type Request =
  | { type: "state" }
  | { type: "ready" }
  | { type: "poll" }
  | { type: "pair-request"; core: string; code: string; origin: string }
  | { type: "pair"; core: string; code: string }
  | { type: "pending-pair" }
  | { type: "unpair" }
  | { type: "settings"; settings: Partial<Settings> }
  | { type: "call"; tool: string; arguments: Record<string, unknown> }
  | { type: "assist"; body: Record<string, unknown> }
  | { type: "learn"; provider: string; page: string; url: string }
  | { type: "run"; taskId: string; here: boolean }
  | { type: "settle"; taskId: string; result: TaskResult }
  | { type: "open-options" }
  | { type: "resume"; provider: string }
  | { type: "task-phase"; id: string; phase: RunningTask["phase"]; before?: string; filled?: string[] }
  | { type: "task-progress"; id: string; note: string }
  | { type: "task-result"; id: string; result: TaskResult }
  | { type: "upload"; product: string; name: string; content_type: string; data?: string; url?: string };

export interface Uploaded {
  file_id: string;
  name: string;
  content_type: string;
}

export type Push =
  | { type: "run-task"; task: Task; phase: RunningTask["phase"]; before?: string; filled?: string[] }
  | { type: "open-panel" }
  | { type: "refresh" };

export interface Answers {
  state: State;
  call: ToolOutcome;
  assist: AssistAnswer;
}

export interface Failure {
  error: string;
  status?: number;
  code?: string;
}

export function isFailure(value: unknown): value is Failure {
  return typeof value === "object" && value !== null && typeof (value as Failure).error === "string";
}
