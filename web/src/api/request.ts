import type { Problem } from "./types";

/** An answer from the service that is not a success. */
export class ServiceError extends Error {
  constructor(
    readonly status: number,
    readonly problem: Problem,
  ) {
    super(`${status} ${problem.code}`);
  }
  /** The person is signed out or not invited any more. */
  get noAccess() {
    return this.status === 401 || this.status === 403;
  }
}

/** Calls the service. Without an answer from it, fetch's own error comes through. */
export async function request<T>(path: string, init?: { method?: string; body?: unknown; headers?: Record<string, string> }): Promise<T> {
  const { method = "GET", body, headers } = init ?? {};
  const answer = await fetch(path, {
    method,
    headers: { ...(body !== undefined && { "Content-Type": "application/json" }), ...headers },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const content: unknown = await answer.json().catch(() => null); // some answers are empty, and some are not ours
  if (answer.ok) return content as T;
  const known = typeof content === "object" && content !== null && "code" in content;
  throw new ServiceError(answer.status, known ? (content as Problem) : { code: "internal" });
}
