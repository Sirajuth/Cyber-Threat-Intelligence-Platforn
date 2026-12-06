"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

/**
 * Administrator Access session store.
 *
 * The operator enters ADMIN_API_TOKEN once via the Administrator Access dialog.
 * The token is held IN MEMORY ONLY for the current page session and is NEVER
 * persisted to localStorage, sessionStorage, cookies, or the URL. It is cleared
 * on 401 responses, explicit lock/logout, navigation away, and page reload.
 */

interface AdminAccessValue {
  token: string | null;
  /** "locked" = no token in memory; "unlocked" = token present in memory. */
  status: "locked" | "unlocked";
  setToken: (token: string | null) => void;
  /** Clear the token (logout/lock, 401, navigation). */
  clear: () => void;
}

const AdminAccessContext = createContext<AdminAccessValue | null>(null);

export function AdminAccessProvider({ children }: { children: ReactNode }) {
  const [token, setTokenState] = useState<string | null>(null);

  // Never restore from any storage: a page reload always starts locked.
  useEffect(() => {
    setTokenState(null);
  }, []);

  const setToken = useCallback((value: string | null) => {
    setTokenState(value);
  }, []);

  const clear = useCallback(() => {
    setTokenState(null);
  }, []);

  const value = useMemo<AdminAccessValue>(
    () => ({
      token,
      status: token ? "unlocked" : "locked",
      setToken,
      clear,
    }),
    [token, setToken, clear],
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
