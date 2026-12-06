"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";

/**
 * Administrator Access session store.
 *
 * The operator enters ADMIN_API_TOKEN once via the Administrator Access dialog.
 * The token is validated against the backend during Unlock (a non-empty input is
 * never sufficient to mark the UI Unlocked). Once validated, the token is held
 * IN MEMORY ONLY for the current page session and is NEVER persisted to
 * localStorage, sessionStorage, cookies, URLs, or any persisted state.
 *
 * The token survives form rerenders, modal close, data refresh, a successful save,
 * and library revalidations. It is cleared only on: explicit Lock, page reload,
 * leaving the AI Configuration page, or a confirmed backend 401 from an
 * authenticated administrative request.
 */

export type AdminStatus = "locked" | "unlocked" | "validating";

interface AdminAccessValue {
  token: string | null;
  status: AdminStatus;
  /** Validate a candidate token against the backend; returns true when valid. */
  unlock: (candidate: string) => Promise<boolean>;
  /** Clear the token (explicit lock / confirmed 401 / navigation). */
  clear: () => void;
  /** Clear the token as a result of a confirmed administrative 401. */
  invalidate: () => void;
  /**
   * Read the current token synchronously. Use this (not a captured render-scope
   * value) inside async handlers so they never act on a stale token.
   */
  getToken: () => string | null;
}

const AdminAccessContext = createContext<AdminAccessValue | null>(null);

async function validateToken(candidate: string): Promise<boolean> {
  // Direct, same-origin proxy call; independent of any component state.
  const res = await fetch("/api/backend/api/v1/ai/providers/validate-admin", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Admin-Token": candidate },
    cache: "no-store",
  });
  return res.ok;
}

export function AdminAccessProvider({ children }: { children: ReactNode }) {
  // The token lives in a ref so it can be read synchronously without stale-closure
  // hazards, and mirrored to state so consumers rerender on change.
  const tokenRef = useRef<string | null>(null);
  const [status, setStatus] = useState<AdminStatus>("locked");

  // A page reload always starts locked: never restore from any storage.
  useEffect(() => {
    tokenRef.current = null;
    setStatus("locked");
  }, []);

  const clear = useCallback(() => {
    tokenRef.current = null;
    setStatus("locked");
  }, []);

  const invalidate = useCallback(() => {
    // A confirmed administrative 401 relocks the session.
    tokenRef.current = null;
    setStatus("locked");
  }, []);

  const unlock = useCallback(async (candidate: string) => {
    const trimmed = candidate.trim();
    if (!trimmed) return false;
    setStatus("validating");
    let valid = false;
    try {
      valid = await validateToken(trimmed);
    } catch {
      // Network error is NOT a confirmed 401: return false but do not relock an
      // already-valid session. The caller decides the user-facing message.
      setStatus(tokenRef.current ? "unlocked" : "locked");
      return false;
    }
    if (valid) {
      tokenRef.current = trimmed;
      setStatus("unlocked");
      return true;
    }
    // Invalid token: remain/return locked.
    if (!tokenRef.current) setStatus("locked");
    return false;
  }, []);

  const getToken = useCallback(() => tokenRef.current, []);

  const value = useMemo<AdminAccessValue>(
    () => ({
      token: tokenRef.current,
      status,
      unlock,
      clear,
      invalidate,
      getToken,
    }),
    [status, unlock, clear, invalidate, getToken],
  );

  return (
    <AdminAccessContext.Provider value={value}>{children}</AdminAccessContext.Provider>
  );
}

export function useAdminAccess(): AdminAccessValue {
  const ctx = useContext(AdminAccessContext);
  if (!ctx) {
    throw new Error("useAdminAccess must be used within an AdminAccessProvider");
  }
  return ctx;
}
