/**
 * Shared frontend API client for CampusConnect.
 * Keeps CSRF token in memory only; never uses localStorage or sessionStorage.
 */

const STATE_CHANGING_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

let csrfTokenInMemory = null;

/**
 * Store the active CSRF token in memory for state-changing requests.
 */
export function setCsrfToken(token) {
  if (typeof token === "string" && token.trim().length > 0) {
    csrfTokenInMemory = token.trim();
  } else {
    csrfTokenInMemory = null;
  }
}

/**
 * Clear the CSRF token from memory (used on logout or expired/invalid session).
 */
export function clearCsrfToken() {
  csrfTokenInMemory = null;
}

/**
 * Read the current in-memory CSRF token (or null if unset).
 */
export function getCsrfToken() {
  return csrfTokenInMemory;
}

/**
 * Build a custom error object that includes HTTP status, message, and response data.
 */
function buildApiError(status, message, data = null) {
  const err = new Error(message);
  err.name = "ApiError";
  err.status = status;
  err.data = data;
  return err;
}

/**
 * Parse a Fetch Response safely for JSON, plain text, or empty bodies (such as 204).
 */
async function parseResponseBody(response) {
  if (response.status === 204) {
    return null;
  }

  const rawText = await response.text();
  if (!rawText || !rawText.trim()) {
    return null;
  }

  const contentType = (response.headers.get("Content-Type") || "").toLowerCase();
  if (contentType.includes("application/json")) {
    try {
      return JSON.parse(rawText);
    } catch {
      throw buildApiError(
        response.status,
        "Server returned invalid JSON.",
        rawText
      );
    }
  }

  try {
    return JSON.parse(rawText);
  } catch {
    return rawText;
  }
}

/**
 * Core HTTP request helper that handles session cookies, CSRF headers, and error checking.
 */
export async function apiRequest(method, url, body = null, customHeaders = {}) {
  const normalizedMethod = String(method || "GET").toUpperCase();
  const headers = new Headers({
    Accept: "application/json",
    ...(customHeaders && typeof customHeaders === "object" ? customHeaders : {}),
  });

  if (
    STATE_CHANGING_METHODS.has(normalizedMethod) &&
    csrfTokenInMemory &&
    !headers.has("X-CSRF-Token")
  ) {
    headers.set("X-CSRF-Token", csrfTokenInMemory);
  }

  const fetchOptions = {
    method: normalizedMethod,
    credentials: "same-origin",
    headers,
  };

  if (body !== null && body !== undefined) {
    if (typeof body === "string") {
      if (!headers.has("Content-Type")) {
        headers.set("Content-Type", "application/json");
      }
      fetchOptions.body = body;
    } else {
      if (!headers.has("Content-Type")) {
        headers.set("Content-Type", "application/json");
      }
      fetchOptions.body = JSON.stringify(body);
    }
  }

  let response;
  try {
    response = await fetch(url, fetchOptions);
  } catch (networkError) {
    throw buildApiError(
      0,
      networkError && networkError.message
        ? `Network error: ${networkError.message}`
        : "Network error while contacting server.",
      null
    );
  }

  const payload = await parseResponseBody(response);

  if (!response.ok) {
    if (response.status === 401) {
      clearCsrfToken();
    }

    const serverMessage =
      payload && typeof payload === "object" && typeof payload.error === "string"
        ? payload.error
        : payload && typeof payload === "object" && typeof payload.message === "string"
        ? payload.message
        : `Request failed with status ${response.status}.`;

    throw buildApiError(response.status, serverMessage, payload);
  }

  return payload;
}

/**
 * Send a GET request to a relative API path (with optional query parameters object).
 */
export function apiGet(url, params = null) {
  let finalUrl = url;
  if (params && typeof params === "object") {
    const searchParams = new URLSearchParams();
    for (const [key, value] of Object.entries(params)) {
      if (value !== undefined && value !== null && String(value) !== "") {
        searchParams.append(key, String(value));
      }
    }
    const queryString = searchParams.toString();
    if (queryString) {
      finalUrl += (url.includes("?") ? "&" : "?") + queryString;
    }
  }
  return apiRequest("GET", finalUrl);
}

/**
 * Send a POST request with an optional JSON body.
 */
export function apiPost(url, body = null) {
  return apiRequest("POST", url, body);
}

/**
 * Send a PUT request with an optional JSON body.
 */
export function apiPut(url, body = null) {
  return apiRequest("PUT", url, body);
}

/**
 * Send a PATCH request with an optional JSON body.
 */
export function apiPatch(url, body = null) {
  return apiRequest("PATCH", url, body);
}

/**
 * Send a DELETE request with an optional JSON body.
 */
export function apiDelete(url, body = null) {
  return apiRequest("DELETE", url, body);
}

/**
 * Authenticate with email and password, store the returned CSRF token in memory,
 * and return the login response payload.
 */
export async function login(email, password) {
  clearCsrfToken();
  const data = await apiPost("/api/auth/login", { email, password });
  if (data && typeof data.csrf_token === "string") {
    setCsrfToken(data.csrf_token);
  }
  return data;
}

/**
 * Log out the current session (sending X-CSRF-Token if present) and clear
 * the in-memory CSRF token.
 */
export async function logout() {
  try {
    return await apiPost("/api/auth/logout");
  } finally {
    clearCsrfToken();
  }
}

/**
 * Fetch the active user profile and refresh the in-memory CSRF token if returned.
 */
export async function getCurrentUser() {
  const data = await apiGet("/api/auth/me");
  if (data && typeof data.csrf_token === "string") {
    setCsrfToken(data.csrf_token);
  }
  return data;
}
