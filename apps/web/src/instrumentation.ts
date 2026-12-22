import { checkProduction } from "./lib/production";

function stop(error: unknown): never {
  console.error("This web does not start:", error instanceof Error ? error.message : error);
  if (process.env.NEXT_RUNTIME === "nodejs") process.exit(1);
  throw error;
}

export function register() {
  try {
    checkProduction();
  } catch (error) {
    stop(error);
  }
}
