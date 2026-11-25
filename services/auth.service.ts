import type { AuthSession } from "@/types";
import { DEMO_CREDENTIALS, SEED_PROFILE } from "@/mocks/profile";
import { mockDelay } from "./api";

const SESSION_KEY = "finpilot.session.v1";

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

export const authService = {
  async signIn(email: string, password: string): Promise<AuthSession> {
    if (!email.includes("@")) throw new Error("Email không hợp lệ.");
    if (password.length < 6) throw new Error("Mật khẩu cần ít nhất 6 ký tự.");

    const isDemo =
      email.trim().toLowerCase() === DEMO_CREDENTIALS.email &&
      password === DEMO_CREDENTIALS.password;

    const session: AuthSession = {
      email: email.trim(),
      name: isDemo ? SEED_PROFILE.name : nameFromEmail(email),
      signedInAt: new Date().toISOString(),
      isDemo,
    };

    if (isBrowser()) window.localStorage.setItem(SESSION_KEY, JSON.stringify(session));
    return mockDelay(session, 500);
  },

  async signUp(name: string, email: string, password: string): Promise<AuthSession> {
    if (name.trim().length < 2) throw new Error("Vui lòng nhập họ tên.");
    if (!email.includes("@")) throw new Error("Email không hợp lệ.");
    if (password.length < 6) throw new Error("Mật khẩu cần ít nhất 6 ký tự.");

    const session: AuthSession = {
      email: email.trim(),
      name: name.trim(),
      signedInAt: new Date().toISOString(),
      isDemo: false,
    };

    if (isBrowser()) window.localStorage.setItem(SESSION_KEY, JSON.stringify(session));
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
    if (isBrowser()) window.localStorage.removeItem(SESSION_KEY);
  },
};

export { DEMO_CREDENTIALS };
