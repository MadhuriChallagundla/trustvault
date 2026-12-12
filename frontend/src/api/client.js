import axios from "axios";

const rawBase = (import.meta.env.VITE_API_BASE_URL || "").trim().replace(/\/+$/, "");
export const API_BASE_URL = rawBase
  ? rawBase.endsWith("/api")
    ? rawBase
    : `${rawBase}/api`
  : "/api";

export function getDownloadUrl(documentId) {
  return `${API_BASE_URL}/documents/${documentId}/download`;
}

const api = axios.create({
  baseURL: API_BASE_URL,
  withCredentials: true,
});

let csrfTokenCache = null;

export function clearCsrfToken() {
  csrfTokenCache = null;
}

export async function ensureCsrfToken() {
  if (csrfTokenCache) {
    return csrfTokenCache;
  }
  const resp = await api.get("/auth/csrf-token");
  csrfTokenCache = resp.data.csrf_token;
  return csrfTokenCache;
}

const MUTATING_METHODS = new Set(["post", "put", "patch", "delete"]);

api.interceptors.request.use(async (config) => {
  const method = (config.method || "get").toLowerCase();
  if (MUTATING_METHODS.has(method)) {
    const token = await ensureCsrfToken();
    config.headers = config.headers || {};
    config.headers["X-CSRFToken"] = token;
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const original = error.config;
    const msg = error.response?.data?.error || "";
    if (
      error.response?.status === 400 &&
      msg.toLowerCase().includes("csrf") &&
      original &&
      !original._csrfRetried
    ) {
      original._csrfRetried = true;
      clearCsrfToken();
      const freshToken = await ensureCsrfToken();
      original.headers = original.headers || {};
      original.headers["X-CSRFToken"] = freshToken;
      return api(original);
    }
    return Promise.reject(error);
  }
);

export function getErrorMessage(err, fallback = "An unexpected error occurred.") {
  return err?.response?.data?.error || err?.message || fallback;
}

export default api;
