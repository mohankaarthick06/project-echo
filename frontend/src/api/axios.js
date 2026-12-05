import axios from "axios";

export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.replace(/\/+$/, "") || "http://localhost:8000";

const SCOPE_STORAGE_KEY = "project_echo_scope";

export function getStoredScope() {
  try {
    const raw = localStorage.getItem(SCOPE_STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw);
      return {
        organizationId: parsed.organizationId || "org_demo",
        projectId: parsed.projectId || "project_echo",
        principalId: parsed.principalId || "dev-local-principal",
      };
    }
  } catch {
    // Ignore storage read failures
  }
  return {
    organizationId: "org_demo",
    projectId: "project_echo",
    principalId: "dev-local-principal",
  };
}

export function saveStoredScope(scope) {
  try {
    localStorage.setItem(SCOPE_STORAGE_KEY, JSON.stringify(scope));
  } catch {
    // Ignore storage write failures
  }
}

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 45000,
});

apiClient.interceptors.request.use((config) => {
  const scope = getStoredScope();
  config.headers = config.headers || {};
  if (!config.headers["X-Organization-ID"]) {
    config.headers["X-Organization-ID"] = scope.organizationId;
  }
  if (!config.headers["X-Principal-ID"]) {
    config.headers["X-Principal-ID"] = scope.principalId;
  }
  return config;
});

/**
 * Normalize errors from Member 1/4 (`{error: {code, message}}`) and FastAPI (`{detail}`)
 */
export function extractApiError(error, fallback = "Request failed") {
  if (!error) return fallback;
  if (error.response?.data) {
    const data = error.response.data;
    if (data.error?.message) {
      return data.error.code
        ? `${data.error.message} (${data.error.code})`
        : data.error.message;
    }
    if (typeof data.detail === "string") {
      return data.detail;
    }
    if (Array.isArray(data.detail) && data.detail.length > 0) {
      return data.detail.map((d) => d.msg || JSON.stringify(d)).join("; ");
    }
  }
  if (error.code === "ERR_NETWORK" || error.message === "Network Error") {
    return `Cannot reach Project Echo backend at ${API_BASE_URL}. Verify the FastAPI server is running.`;
  }
  return error.message || fallback;
}
