export interface FixtureStore {
  code: string;
  token: string;
  locale: string;
  posts: { id: string; host: string; fields: Record<string, any>; closed: boolean; at: string }[];
  people: Record<string, string>[];
  tasks: Record<string, any>[];
  results: Record<string, any>[];
  notes: { id: string; note: string }[];
  learned: { provider: string; page: string; url: string }[];
  calls: { tool: string; arguments: Record<string, any> }[];
  assists: Record<string, any>[];
  pairings: Record<string, any>[];
  sites: Record<string, Record<string, string>>;
  job: Record<string, any>;
  products: Record<string, any>[];
  tools: Record<string, unknown>;
  assist: Record<string, Record<string, unknown>>;
}

export declare const HOSTS: string[];
export declare function fresh(): FixtureStore;
export declare function start(options?: { sitesPort?: number; corePort?: number }): Promise<{
  store: FixtureStore;
  ports: { sites: number; core: number };
  coreUrl: string;
  resolverRules: string;
  close: () => Promise<unknown>;
}>;
