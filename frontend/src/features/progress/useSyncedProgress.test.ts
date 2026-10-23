/**
 * The save hook's timing rules, tested with fake timers so the result never
 * depends on how fast the machine is.
 */
import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../../api/http";
import { SAVE_DELAY_MS, useSyncedProgress, type ProgressAdapter } from "./useSyncedProgress";

interface P {
  text: string;
  count: number; // a server-owned field: changing it alone must not trigger a save
}
interface R {
  revision: number;
  text: string;
}

function deferred<T>() {
  let resolve!: (v: T) => void;
  let reject!: (e: unknown) => void;
  const promise = new Promise<T>((res, rej) => ((resolve = res), (reject = rej)));
  return { promise, resolve, reject };
}

function makeAdapter(save: ProgressAdapter<P, R>["save"]): ProgressAdapter<P, R> {
  return {
    key: "puzzle:1",
    load: vi.fn(async () => ({ revision: 1, text: "saved" })),
    save: vi.fn(save),
    restart: vi.fn(async (revision: number) => ({ revision: revision + 1, text: "" })),
    fromServer: (r) => ({ text: r.text, count: 0 }),
    merge: (_r, local) => local,
    persistedChanged: (a, b) => a.text !== b.text,
  };
}

const flush = () => act(async () => {});

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

async function setup(adapter: ProgressAdapter<P, R>) {
  const hook = renderHook(() => useSyncedProgress(adapter, { text: "", count: 0 }));
  await flush(); // the initial load resolves
  expect(hook.result.current.sync.status).toBe("saved");
  return hook;
}

describe("useSyncedProgress", () => {
  it("batches a burst of edits into one save after the pause", async () => {
    const adapter = makeAdapter(async (revision, p) => ({ revision: revision + 1, text: p.text }));
    const { result } = await setup(adapter);
    for (const text of ["a", "ab", "abc"]) {
      act(() => result.current.update((p) => ({ ...p, text })));
      act(() => vi.advanceTimersByTime(SAVE_DELAY_MS - 1)); // each edit restarts the pause
    }
    expect(adapter.save).not.toHaveBeenCalled();
    expect(result.current.sync.status).toBe("unsaved");
    await act(async () => vi.advanceTimersByTime(1));
    expect(adapter.save).toHaveBeenCalledTimes(1);
    expect(adapter.save).toHaveBeenCalledWith(1, { text: "abc", count: 0 }, false);
    expect(result.current.sync.status).toBe("saved");
    expect(result.current.sync.revision).toBe(2);
  });

  it("does not save changes to server-owned fields", async () => {
    const adapter = makeAdapter(async (revision, p) => ({ revision: revision + 1, text: p.text }));
    const { result } = await setup(adapter);
    act(() => result.current.update((p) => ({ ...p, count: p.count + 1 })));
    await act(async () => vi.advanceTimersByTime(SAVE_DELAY_MS * 3));
    expect(adapter.save).not.toHaveBeenCalled();
    expect(result.current.progress.count).toBe(1);
  });

  it("saves an edit made while a save is in flight, on top of the new revision", async () => {
    const first = deferred<R>();
    const adapter = makeAdapter(async (revision, p) => (revision === 1 ? first.promise : { revision: revision + 1, text: p.text }));
    const { result } = await setup(adapter);
    act(() => result.current.update((p) => ({ ...p, text: "one" })));
    await act(async () => vi.advanceTimersByTime(SAVE_DELAY_MS));
    expect(result.current.sync.status).toBe("saving");
    act(() => result.current.update((p) => ({ ...p, text: "two" }))); // typed during the save
    await act(async () => first.resolve({ revision: 2, text: "one" }));
    expect(result.current.sync.status).toBe("unsaved"); // "two" is not saved yet, and says so
    expect(result.current.progress.text).toBe("two"); // the server response did not overwrite it
    await act(async () => vi.advanceTimersByTime(SAVE_DELAY_MS));
    expect(adapter.save).toHaveBeenLastCalledWith(2, { text: "two", count: 0 }, false);
    expect(result.current.sync.status).toBe("saved");
  });

  it("keeps the work and stops saving on a conflict until the player chooses", async () => {
    const adapter = makeAdapter(async () => {
      throw new ApiError(409, "stale_revision", "Saved elsewhere.", { current_revision: 5 });
    });
    const { result } = await setup(adapter);
    act(() => result.current.update((p) => ({ ...p, text: "mine" })));
    await act(async () => vi.advanceTimersByTime(SAVE_DELAY_MS));
    expect(result.current.sync.status).toBe("conflict");
    act(() => result.current.update((p) => ({ ...p, text: "mine, edited" })));
    await act(async () => vi.advanceTimersByTime(SAVE_DELAY_MS * 3));
    expect(adapter.save).toHaveBeenCalledTimes(1); // no automatic overwrite attempts
    expect(result.current.progress.text).toBe("mine, edited");
  });

  it("keeps the work after a failed save and retries on request", async () => {
    let fail = true;
    const adapter = makeAdapter(async (revision, p) => {
      if (fail) throw new ApiError(503, "database_unavailable", "Down.");
      return { revision: revision + 1, text: p.text };
    });
    const { result } = await setup(adapter);
    act(() => result.current.update((p) => ({ ...p, text: "important" })));
    await act(async () => vi.advanceTimersByTime(SAVE_DELAY_MS));
    expect(result.current.sync.status).toBe("error");
    expect(result.current.sync.error).toBe("Down.");
    expect(result.current.progress.text).toBe("important");
    fail = false;
    await act(async () => result.current.sync.retry());
    expect(result.current.sync.status).toBe("saved");
  });

  it("sends pending work when the page is left inside the app", async () => {
    const adapter = makeAdapter(async (revision, p) => ({ revision: revision + 1, text: p.text }));
    const { result, unmount } = await setup(adapter);
    act(() => result.current.update((p) => ({ ...p, text: "last words" })));
    unmount();
    await flush();
    expect(adapter.save).toHaveBeenCalledWith(1, { text: "last words", count: 0 }, true); // keepalive
  });
});
