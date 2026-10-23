/**
 * Who is signed in, as confirmed by the server.
 *
 * On start the app asks GET /api/auth/session; nothing in browser storage is
 * treated as proof of identity. The session id stays in an HttpOnly cookie;
 * only the CSRF token is held here, in memory.
 *
 * `workingUserId` is the account that pages holding unsaved private work
 * should keep using. It changes when a different user signs in (so their
 * pages start fresh and nothing of the previous user remains), becomes null
 * after an explicit sign-out, but survives an *expired* session, so a page
 * can keep the player's unsaved work on screen and ask them to sign in again.
 */
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";

import { getSession, logout, type SessionState, type User } from "../../api/auth";
import { setCsrfToken, setUnauthorizedHandler } from "../../api/http";

export type AuthStatus = "loading" | "anonymous" | "authenticated";

export interface AuthValue {
  status: AuthStatus;
  user: User | null;
  /** The server ended the session while this page was open. */
  expired: boolean;
  /** The session check itself failed (e.g. the API is unreachable). */
  checkFailed: boolean;
  workingUserId: string | null;
  applySession: (state: SessionState) => void;
  signOut: () => Promise<void>;
  refresh: () => Promise<void>;
  updateUser: (user: User) => void;
}

const AuthContext = createContext<AuthValue | null>(null);

export const ANONYMOUS: SessionState = { authenticated: false, user: null, csrf_token: null, expires_at: null };

export function AuthProvider({ children, initial }: { children: ReactNode; initial?: SessionState }) {
  const [status, setStatus] = useState<AuthStatus>(initial ? (initial.authenticated ? "authenticated" : "anonymous") : "loading");
  const [user, setUser] = useState<User | null>(initial?.authenticated ? initial.user : null);
  const [expired, setExpired] = useState(false);
  const [checkFailed, setCheckFailed] = useState(false);
  const [workingUserId, setWorkingUserId] = useState<string | null>(initial?.authenticated ? (initial.user?.id ?? null) : null);
  const statusRef = useRef(status);
  statusRef.current = status;

  const applySession = useCallback((state: SessionState) => {
    const signedIn = state.authenticated && state.user !== null;
    setCsrfToken(signedIn ? state.csrf_token : null);
    setUser(signedIn ? state.user : null);
    setStatus(signedIn ? "authenticated" : "anonymous");
    setExpired(false);
    setCheckFailed(false);
    setWorkingUserId(signedIn ? state.user!.id : null);
  }, []);

  const refresh = useCallback(async () => {
    try {
      applySession(await getSession());
    } catch {
      setCsrfToken(null);
      setUser(null);
      setStatus("anonymous");
      setCheckFailed(true);
    }
  }, [applySession]);

  useEffect(() => {
    if (initial) {
      setCsrfToken(initial.authenticated ? initial.csrf_token : null);
      return;
    }
    void refresh();
    // Only on mount; `initial` is a test/bootstrap value.
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      if (statusRef.current !== "authenticated") return;
      // The server no longer accepts the session: drop private identity, but
      // keep workingUserId so open pages can hold on to unsaved work.
      setCsrfToken(null);
      setUser(null);
      setStatus("anonymous");
      setExpired(true);
    });
    return () => setUnauthorizedHandler(null);
  }, []);

  const signOut = useCallback(async () => {
    await logout(); // throws if the server could not be told; the caller reports it
    applySession(ANONYMOUS);
  }, [applySession]);

  const updateUser = useCallback((next: User) => setUser(next), []);

  const value = useMemo<AuthValue>(
    () => ({ status, user, expired, checkFailed, workingUserId, applySession, signOut, refresh, updateUser }),
    [status, user, expired, checkFailed, workingUserId, applySession, signOut, refresh, updateUser],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used inside <AuthProvider>");
  return value;
}
