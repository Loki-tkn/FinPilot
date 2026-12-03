/**
 * Central API configuration.
 *
 * Leaving NEXT_PUBLIC_API_BASE_URL empty keeps the app in mock mode, where every
 * service reads/writes the local demo database. Pointing it at the FastAPI
 * server (e.g. http://localhost:8000/api) switches all services to HTTP without
 * touching the UI: the response shapes are the same TypeScript interfaces.
 */
export const API_BASE_URL = (process.env.NEXT_PUBLIC_API_BASE_URL ?? "").replace(/\/$/, "");

export const USE_MOCK_API = API_BASE_URL.length === 0;

const TOKEN_KEY = "finpilot.token.v1";

function isBrowser(): boolean {
  return typeof window !== "undefined" && typeof window.localStorage !== "undefined";
}

export function getAccessToken(): string | null {
  if (!isBrowser()) return null;
  try {
    return window.localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setAccessToken(token: string | null): void {
  if (!isBrowser()) return;
  if (token) window.localStorage.setItem(TOKEN_KEY, token);
  else window.localStorage.removeItem(TOKEN_KEY);
}

export function clearAccessToken(): void {
  if (!isBrowser()) return;
  window.localStorage.removeItem(TOKEN_KEY);
}

export function mockDelay<T>(value: T, ms = 280): Promise<T> {
  return new Promise((resolve) => {
    setTimeout(() => resolve(value), ms);
  });
}

export class ApiError extends Error {
  status: number;
  /** Machine-readable error code from the backend (e.g. "file_password_required"). */
  code?: string;

  constructor(message: string, status = 500, code?: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

export async function apiRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const token = getAccessToken();
  const isFormData = typeof FormData !== "undefined" && init?.body instanceof FormData;

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers: {
        ...(isFormData ? {} : { "Content-Type": "application/json" }),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...(init?.headers ?? {}),
      },
      cache: "no-store",
    });
  } catch {
    // Network failure, CORS rejection or a 5xx without CORS headers all surface as a bare
    // "Failed to fetch"; give the user something actionable instead.
    throw new ApiError("Không kết nối được máy chủ FinPilot. Hãy kiểm tra backend đang chạy rồi thử lại.", 0);
  }

  if (!response.ok) {
    let message = "Không thể kết nối tới máy chủ.";
    let code: string | undefined;
    try {
      const body = (await response.json()) as { detail?: string; message?: string; code?: string };
      message = body.detail ?? body.message ?? message;
      code = body.code;
    } catch {
      // Keep the default message when the body is not JSON.
    }
    throw new ApiError(message, response.status, code);
  }

  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export function apiUpload<T>(path: string, formData: FormData): Promise<T> {
  return apiRequest<T>(path, { method: "POST", body: formData });
}

export interface TransactionPageResponse<T> {
  items: T[];
  total: number;
  page: number;
  pageSize: number;
  pages: number;
  totals: { income: number; expense: number };
}
