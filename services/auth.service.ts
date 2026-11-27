import type { AuthSession } from "@/types";
import { DEMO_CREDENTIALS, SEED_PROFILE } from "@/mocks/profile";
import {
  apiRequest,
  clearAccessToken,
  mockDelay,
  setAccessToken,
  USE_MOCK_API,
} from "./api";

const SESSION_KEY = "finpilot.session.v1";

interface AuthResponse {
  accessToken: string;
  tokenType: string;
  expiresIn: number;
  session: AuthSession;
}

function isBrowser(): boolean {
  return typeof window !== "undefined" && typeof window.localStorage !== "undefined";
}

function nameFromEmail(email: string): string {
  const handle = email.split("@")[0] ?? "bạn";
  return handle
    .replace(/[._-]+/g, " ")
    .split(" ")
    .filter(Boolean)
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}

function persistSession(session: AuthSession): void {
  if (isBrowser()) window.localStorage.setItem(SESSION_KEY, JSON.stringify(session));
}

function validate(email: string, password: string): void {
  if (!email.includes("@")) throw new Error("Email không hợp lệ.");
  if (password.length < 6) throw new Error("Mật khẩu cần ít nhất 6 ký tự.");
}

export const authService = {
  async signIn(email: string, password: string): Promise<AuthSession> {
    validate(email, password);

    if (!USE_MOCK_API) {
      const response = await apiRequest<AuthResponse>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email: email.trim(), password }),
      });
      setAccessToken(response.accessToken);
      persistSession(response.session);
      return response.session;
    }

    const isDemo =
      email.trim().toLowerCase() === DEMO_CREDENTIALS.email &&
      password === DEMO_CREDENTIALS.password;

    const session: AuthSession = {
      email: email.trim(),
      name: isDemo ? SEED_PROFILE.name : nameFromEmail(email),
      signedInAt: new Date().toISOString(),
      isDemo,
    };

    persistSession(session);
    return mockDelay(session, 500);
  },

  async signUp(name: string, email: string, password: string): Promise<AuthSession> {
    if (name.trim().length < 2) throw new Error("Vui lòng nhập họ tên.");
    validate(email, password);

    if (!USE_MOCK_API) {
      const response = await apiRequest<AuthResponse>("/auth/register", {
        method: "POST",
        body: JSON.stringify({ name: name.trim(), email: email.trim(), password }),
      });
      setAccessToken(response.accessToken);
      persistSession(response.session);
      return response.session;
    }

    const session: AuthSession = {
      email: email.trim(),
      name: name.trim(),
      signedInAt: new Date().toISOString(),
      isDemo: false,
    };

    persistSession(session);
    return mockDelay(session, 650);
  },

  getSession(): AuthSession | null {
    if (!isBrowser()) return null;
    try {
      const raw = window.localStorage.getItem(SESSION_KEY);
      return raw ? (JSON.parse(raw) as AuthSession) : null;
    } catch {
      return null;
    }
  },

  signOut(): void {
    if (isBrowser()) {
      window.localStorage.removeItem(SESSION_KEY);
      clearAccessToken();
    }
  },
};

export { DEMO_CREDENTIALS };
