/** Typed fetch wrapper speaking the backend's error envelope.

Every non-2xx response from the backend has the shape
  {"error": {"code": string, "message": string, "details"?: object}}
Field-level problems arrive in details.field_errors and are surfaced on
ApiError.fieldErrors so forms can map them back to inputs.
*/

export interface FieldError {
  field: string;
  message: string;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly fieldErrors: FieldError[];
  readonly details: Record<string, unknown> | null;

  constructor(
    status: number,
    code: string,
    message: string,
    fieldErrors: FieldError[] = [],
    details: Record<string, unknown> | null = null,
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.fieldErrors = fieldErrors;
    this.details = details;
  }
}

interface ErrorEnvelope {
  error?: {
    code?: unknown;
    message?: unknown;
    details?: { field_errors?: unknown } & Record<string, unknown>;
  };
}

async function request<T>(
  method: string,
  path: string,
  body?: unknown,
  signal?: AbortSignal,
  headers?: Record<string, string>,
  raw = false,
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, {
      method,
      headers: raw
        ? headers
        : {
            ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
            ...(headers ?? {}),
          },
      body: raw ? (body as BodyInit) : body !== undefined ? JSON.stringify(body) : undefined,
      signal,
    });
  } catch (error) {
    // An aborted request is rethrown so callers can ignore it.
    if (signal?.aborted) throw error;
    throw new ApiError(0, "network_error", "Cannot reach the server. Check that the backend is running.");
  }

  if (!response.ok) {
    let payload: ErrorEnvelope | null = null;
    try {
      payload = (await response.json()) as ErrorEnvelope;
    } catch {
      // Non-JSON error body; fall through to the generic message.
    }
    const envelope = payload?.error;
    const rawFieldErrors = envelope?.details?.field_errors;
    const fieldErrors = Array.isArray(rawFieldErrors)
      ? (rawFieldErrors as FieldError[])
      : [];
    // A write was rejected because no operator is signed in (ADR 0014).
    // Tell the app so it can show the login page — except for the auth
    // endpoints themselves, which handle their own errors.
    if (
      response.status === 401 &&
      envelope?.code === "unauthenticated" &&
      !path.startsWith("/api/auth/")
    ) {
      window.dispatchEvent(new CustomEvent("auth:unauthenticated"));
    }
    throw new ApiError(
      response.status,
      typeof envelope?.code === "string" ? envelope.code : "http_error",
      typeof envelope?.message === "string"
        ? envelope.message
        : `Request failed with status ${response.status}.`,
      fieldErrors,
      envelope?.details ?? null,
    );
  }

  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export const api = {
  get: <T>(path: string, signal?: AbortSignal) => request<T>("GET", path, undefined, signal),
  post: <T>(path: string, body?: unknown, options?: { headers?: Record<string, string> }) =>
    request<T>("POST", path, body, undefined, options?.headers),
  /** POST a raw payload (e.g. CSV file bytes) with explicit headers. */
  postRaw: <T>(
    path: string,
    body: Blob | ArrayBuffer | string,
    headers: Record<string, string> = {},
  ) => request<T>("POST", path, body, undefined, headers, true),
  patch: <T>(path: string, body?: unknown) => request<T>("PATCH", path, body),
};
