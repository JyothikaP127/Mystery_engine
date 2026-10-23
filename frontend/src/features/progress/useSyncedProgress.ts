/**
 * Progress saved to the player's account, with honest save states.
 *
 * - Edits apply on screen immediately and are saved after a short pause
 *   (one request per burst of edits, not per click).
 * - Every save sends the revision it was based on. If another device saved
 *   first, the server refuses (409) and the player chooses: load the saved
 *   version or keep this one. Nothing is overwritten silently.
 * - A failed save keeps the work on screen and says it is not saved.
 * - Leaving the page with unsaved work asks first; leaving inside the app
 *   or hiding the tab sends a last save.
 * - Counters and completion come from the server (its answer checks); only
 *   the player's own work is sent.
 */
import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError } from "../../api/http";

export type SyncStatus = "loading" | "load-error" | "saved" | "unsaved" | "saving" | "error" | "conflict";

export interface ProgressAdapter<P, R extends { revision: number }> {
  /** Changes when the thing being played changes (slug + version). */
  key: string;
  load: (signal: AbortSignal) => Promise<R>;
  save: (revision: number, progress: P, keepalive?: boolean) => Promise<R>;
  restart: (revision: number) => Promise<R>;
  fromServer: (response: R) => P;
  /** After a save: keep local work, take server-owned fields from the response. */
  merge: (response: R, local: P) => P;
  /** True when the change touches what is saved (not just counters). */
  persistedChanged: (prev: P, next: P) => boolean;
}

export interface Sync {
  status: SyncStatus;
  error: string | null;
  /** The saved revision on the server (0 = nothing saved yet). */
  revision: number;
  retry: () => void;
  loadSaved: () => Promise<void>;
  keepMine: () => Promise<void>;
  saveNow: () => Promise<boolean>;
}

export const SAVE_DELAY_MS = 1200;

const message = (e: unknown, fallback: string) => (e instanceof ApiError ? e.message : fallback);

export function useSyncedProgress<P, R extends { revision: number }>(adapter: ProgressAdapter<P, R>, empty: P) {
  const a = useRef(adapter);
  a.current = adapter;

  const [progress, setProgress] = useState<P>(empty);
  const [status, setStatusState] = useState<SyncStatus>("loading");
  const [error, setError] = useState<string | null>(null);
  const [revision, setRevision] = useState(0);
  const [loadAttempt, setLoadAttempt] = useState(0);

  const latest = useRef(progress);
  const statusRef = useRef<SyncStatus>("loading");
  const revisionRef = useRef(0);
  const dirty = useRef(false);
  const editSeq = useRef(0);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const inFlight = useRef<Promise<boolean> | null>(null);
  const mounted = useRef(true);

  const setStatus = (s: SyncStatus) => {
    statusRef.current = s;
    if (mounted.current) setStatusState(s);
  };
  const setRev = (r: number) => {
    revisionRef.current = r;
    if (mounted.current) setRevision(r);
  };
  const replace = (p: P) => {
    latest.current = p;
    if (mounted.current) setProgress(p);
  };

  // ------------------------------------------------------------------ load
  useEffect(() => {
    const controller = new AbortController();
    setStatus("loading");
    a.current
      .load(controller.signal)
      .then((r) => {
        setRev(r.revision);
        dirty.current = false;
        replace(a.current.fromServer(r));
        setError(null);
        setStatus("saved");
      })
      .catch((e: unknown) => {
        if (controller.signal.aborted) return;
        setError(message(e, "Your saved progress could not be loaded."));
        setStatus("load-error");
      });
    return () => controller.abort();
  }, [adapter.key, loadAttempt]);

  // ------------------------------------------------------------------ save
  const saveNow = useCallback(async (keepalive = false): Promise<boolean> => {
    if (timer.current) {
      clearTimeout(timer.current);
      timer.current = null;
    }
    if (inFlight.current) await inFlight.current;
    if (!dirty.current) return true;
    if (statusRef.current === "conflict" || statusRef.current === "loading" || statusRef.current === "load-error") return false;
    const seq = editSeq.current;
    setStatus("saving");
    const run = a.current
      .save(revisionRef.current, latest.current, keepalive)
      .then((r) => {
        setRev(r.revision);
        if (editSeq.current === seq) dirty.current = false;
        replace(a.current.merge(r, latest.current));
        setError(null);
        setStatus(dirty.current ? "unsaved" : "saved");
        return true;
      })
      .catch((e: unknown) => {
        if (e instanceof ApiError && e.code === "stale_revision") {
          setError(e.message);
          setStatus("conflict");
        } else {
          setError(message(e, "Your progress could not be saved."));
          setStatus("error");
        }
        return false;
      });
    inFlight.current = run;
    const ok = await run;
    inFlight.current = null;
    if (ok && dirty.current && mounted.current) schedule();
    return ok;
  }, []);

  const schedule = () => {
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => void saveNow(), SAVE_DELAY_MS);
  };

  const update = useCallback((change: (prev: P) => P) => {
    const prev = latest.current;
    const next = change(prev);
    if (Object.is(next, prev)) return;
    replace(next);
    if (!a.current.persistedChanged(prev, next)) return;
    dirty.current = true;
    editSeq.current += 1;
    if (statusRef.current === "conflict" || statusRef.current === "loading" || statusRef.current === "load-error") return;
    if (statusRef.current !== "saving") setStatus("unsaved");
    schedule();
  }, []);

  // --------------------------------------------------------- conflict paths
  const loadSaved = useCallback(async () => {
    const controller = new AbortController();
    try {
      const r = await a.current.load(controller.signal);
      setRev(r.revision);
      dirty.current = false;
      replace(a.current.fromServer(r));
      setError(null);
      setStatus("saved");
    } catch (e) {
      setError(message(e, "Your saved progress could not be loaded."));
    }
  }, []);

  const keepMine = useCallback(async () => {
    const controller = new AbortController();
    try {
      const r = await a.current.load(controller.signal); // learn the newest revision, then replace it
      setRev(r.revision);
      dirty.current = true;
      setStatus("unsaved");
      await saveNow();
    } catch (e) {
      setError(message(e, "Your progress could not be saved."));
      setStatus("conflict");
    }
  }, [saveNow]);

  const retry = useCallback(() => {
    if (statusRef.current === "load-error") setLoadAttempt((n) => n + 1);
    else void saveNow();
  }, [saveNow]);

  const restart = useCallback(async (): Promise<boolean> => {
    if (dirty.current && !(await saveNow())) return false;
    try {
      const r = await a.current.restart(revisionRef.current);
      setRev(r.revision);
      dirty.current = false;
      replace(a.current.fromServer(r));
      setError(null);
      setStatus("saved");
      return true;
    } catch (e) {
      if (e instanceof ApiError && e.code === "stale_revision") setStatus("conflict");
      else setStatus("error");
      setError(message(e, "The puzzle could not be restarted."));
      return false;
    }
  }, [saveNow]);

  // --------------------------------------------------- leaving with changes
  useEffect(() => {
    mounted.current = true;
    const beforeUnload = (event: BeforeUnloadEvent) => {
      if (dirty.current || statusRef.current === "saving") {
        event.preventDefault();
        event.returnValue = "";
      }
    };
    const pageHide = () => {
      if (dirty.current) void saveNow(true);
    };
    window.addEventListener("beforeunload", beforeUnload);
    window.addEventListener("pagehide", pageHide);
    return () => {
      window.removeEventListener("beforeunload", beforeUnload);
      window.removeEventListener("pagehide", pageHide);
      mounted.current = false;
      if (timer.current) clearTimeout(timer.current);
      // Leaving inside the app: send what is pending (best effort, keepalive).
      if (dirty.current && statusRef.current !== "conflict") void saveNow(true);
    };
  }, [saveNow]);

  const sync: Sync = { status, error, revision, retry, loadSaved, keepMine, saveNow };
  return { progress, update, sync, restart };
}
