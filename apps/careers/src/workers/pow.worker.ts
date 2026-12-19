import { solve } from "../lib/pow";

self.onmessage = (event: MessageEvent<{ token: string; difficulty: number }>) => {
  const { token, difficulty } = event.data;
  self.postMessage({ token, counter: solve(token, difficulty) });
};
