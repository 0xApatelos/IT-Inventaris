import { vi } from "vitest";

export interface MockRoute {
  match: (url: string, init?: RequestInit) => boolean;
  status?: number;
  body?: unknown;
  fail?: Error;
  /** Maximum number of requests this route answers before later routes win. */
  times?: number;
}

/** Stub global fetch with a small routing table. Routes are matched in order;
a route with `times` stops answering after that many matches, letting later
routes with the same matcher handle subsequent calls (e.g. first PATCH → 409,
second PATCH → 200). */
export function mockFetch(routes: MockRoute[]) {
  const counters = new Map<MockRoute, number>();
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const route = routes.find(
      (candidate) =>
        candidate.match(url, init) &&
        (candidate.times === undefined || (counters.get(candidate) ?? 0) < candidate.times),
    );
    if (!route) throw new Error(`mockFetch: no route matched ${url}`);
    counters.set(route, (counters.get(route) ?? 0) + 1);
    if (route.fail) throw route.fail;
    return new Response(JSON.stringify(route.body ?? {}), {
      status: route.status ?? 200,
      headers: { "Content-Type": "application/json" },
    });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}
