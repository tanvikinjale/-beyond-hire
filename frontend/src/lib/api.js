// The one place that talks to the backend. Every page goes through api().

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

export function loginUrl() {
  const here = window.location.pathname + window.location.search;
  return here === "/" ? "/login" : `/login?next=${encodeURIComponent(here)}`;
}

/**
 * api("/api/openings")                                  read
 * api("/api/openings", { method: "POST", json: {...} }) send JSON
 * api("/api/extract-text", { method: "POST", body })    send a form or file
 *
 * A 401 means "not signed in", so the browser goes to /login, unless redirectOn401 is false.
 */
export async function api(path, { json, redirectOn401 = true, ...options } = {}) {
  if (json !== undefined) {
    options.body = JSON.stringify(json);
    options.headers = { "Content-Type": "application/json", ...options.headers };
  }
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new ApiError("Can't reach the server. Check your connection and try again.", 0);
  }
  if (response.status === 401 && redirectOn401) {
    window.location.assign(loginUrl());
    throw new ApiError("Please sign in", 401);
  }
  const isJson = (response.headers.get("content-type") || "").includes("json");
  const data = isJson ? await response.json() : await response.text();
  if (!response.ok) {
    // "detail" is normally a sentence; for badly filled-in fields FastAPI sends a list instead
    const detail = Array.isArray(data?.detail) ? data.detail[0]?.msg : data?.detail;
    throw new ApiError(detail || "Something went wrong on the server. Please try again.", response.status);
  }
  return data;
}
