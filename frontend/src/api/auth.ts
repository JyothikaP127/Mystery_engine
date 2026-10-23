/**
 * Accounts API. Types mirror backend/app/schemas/auth.py. The session id is
 * an HttpOnly cookie and never appears here; only the CSRF token does.
 */
import { requestJson } from "./http";

export interface User {
  id: string;
  email: string;
  display_name: string;
  created_at: string;
}

export interface SessionState {
  authenticated: boolean;
  user: User | null;
  csrf_token: string | null;
  expires_at: string | null;
}

export const getSession = (signal?: AbortSignal) => requestJson<SessionState>("/api/auth/session", { signal });

export const register = (body: { email: string; password: string; display_name: string }) =>
  requestJson<SessionState>("/api/auth/register", { method: "POST", body });

export const login = (body: { email: string; password: string }) =>
  requestJson<SessionState>("/api/auth/login", { method: "POST", body });

export const logout = () => requestJson<void>("/api/auth/logout", { method: "POST" });

export const getAccount = (signal?: AbortSignal) => requestJson<User>("/api/account", { signal });

export const updateProfile = (display_name: string) =>
  requestJson<User>("/api/account", { method: "PATCH", body: { display_name } });

export const changePassword = (current_password: string, new_password: string) =>
  requestJson<SessionState>("/api/account/password", { method: "POST", body: { current_password, new_password } });

export const revokeOtherSessions = () =>
  requestJson<{ revoked: number }>("/api/account/sessions/revoke-others", { method: "POST" });

export const DELETE_PHRASE = "delete my account";

export const deleteAccount = (password: string) =>
  requestJson<void>("/api/account/delete", { method: "POST", body: { password, confirm: DELETE_PHRASE } });
