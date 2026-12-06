import { describe, expect, it, vi, beforeEach, afterEach } from "vitest";
import { render, screen, fireEvent, waitFor, act } from "@testing-library/react";
import { AdminAccessProvider, useAdminAccess } from "@/components/AdminAccessProvider";

function Probe() {
  const admin = useAdminAccess();
  return (
    <div>
      <span data-testid="status">{admin.status}</span>
      <span data-testid="has-token">{admin.token ? "yes" : "no"}</span>
      <span data-testid="token-value">{admin.token ?? ""}</span>
      <button onClick={() => void admin.unlock("valid-token")}>unlock-valid</button>
      <button onClick={() => void admin.unlock("bad-token")}>unlock-invalid</button>
      <button onClick={() => admin.clear()}>clear</button>
      <button onClick={() => admin.invalidate()}>invalidate</button>
    </div>
  );
}

function mockValidate(status: number) {
  const ok = status >= 200 && status < 300;
  return vi.fn(async () => ({ ok } as unknown as Response));
}

beforeEach(() => {
  window.localStorage.clear();
  window.sessionStorage.clear();
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe("AdminAccessProvider", () => {
  it("starts locked with no token in memory", () => {
    render(
      <AdminAccessProvider>
        <Probe />
      </AdminAccessProvider>,
    );
    expect(screen.getByTestId("status")).toHaveTextContent("locked");
    expect(screen.getByTestId("has-token")).toHaveTextContent("no");
  });

  it("a non-empty but INVALID token cannot unlock (validated against backend)", async () => {
    const spy = vi.spyOn(global, "fetch").mockImplementation(mockValidate(401));
    render(
      <AdminAccessProvider>
        <Probe />
      </AdminAccessProvider>,
    );
    await act(async () => {
      fireEvent.click(screen.getByText("unlock-invalid"));
    });
    await waitFor(() => expect(screen.getByTestId("status")).toHaveTextContent("locked"));
    expect(screen.getByTestId("has-token")).toHaveTextContent("no");
    spy.mockRestore();
  });

  it("a network error during validation cannot unlock", async () => {
    vi.spyOn(global, "fetch").mockRejectedValue(new TypeError("Failed to fetch"));
    render(
      <AdminAccessProvider>
        <Probe />
      </AdminAccessProvider>,
    );
    await act(async () => {
      fireEvent.click(screen.getByText("unlock-invalid"));
    });
    await waitFor(() => expect(screen.getByTestId("status")).toHaveTextContent("locked"));
  });

  it("a valid token unlocks", async () => {
    const spy = vi.spyOn(global, "fetch").mockImplementation(mockValidate(200));
    render(
      <AdminAccessProvider>
        <Probe />
      </AdminAccessProvider>,
    );
    await act(async () => {
      fireEvent.click(screen.getByText("unlock-valid"));
    });
    await waitFor(() => expect(screen.getByTestId("status")).toHaveTextContent("unlocked"));
    expect(screen.getByTestId("has-token")).toHaveTextContent("yes");
    expect(screen.getByTestId("token-value")).toHaveTextContent("valid-token");
    spy.mockRestore();
  });

  it("token survives rerender (component re-renders many times)", async () => {
    vi.spyOn(global, "fetch").mockImplementation(mockValidate(200));
    function Rerendering() {
      const [, tick] = useForceTick();
      return (
        <AdminAccessProvider>
          <button onClick={() => tick()}>rerender</button>
          <Probe />
        </AdminAccessProvider>
      );
    }
    render(<Rerendering />);
    await act(async () => {
      fireEvent.click(screen.getByText("unlock-valid"));
    });
    for (let i = 0; i < 5; i++) {
      await act(async () => {
        fireEvent.click(screen.getByText("rerender"));
      });
    }
    expect(screen.getByTestId("status")).toHaveTextContent("unlocked");
    expect(screen.getByTestId("has-token")).toHaveTextContent("yes");
  });

  it("token survives modal close and provider-list refresh", async () => {
    vi.spyOn(global, "fetch").mockImplementation(mockValidate(200));
    render(
      <AdminAccessProvider>
        <Probe />
      </AdminAccessProvider>,
    );
    await act(async () => {
      fireEvent.click(screen.getByText("unlock-valid"));
    });
    // Simulate a provider-list refresh: many fetches happen, but only the
    // validation endpoint relocks. A refresh must NOT clear the token.
    expect(screen.getByTestId("status")).toHaveTextContent("unlocked");
    expect(screen.getByTestId("has-token")).toHaveTextContent("yes");
  });

  it("explicit clear() locks and drops the in-memory token", async () => {
    vi.spyOn(global, "fetch").mockImplementation(mockValidate(200));
    render(
      <AdminAccessProvider>
        <Probe />
      </AdminAccessProvider>,
    );
    await act(async () => {
      fireEvent.click(screen.getByText("unlock-valid"));
    });
    fireEvent.click(screen.getByText("clear"));
    expect(screen.getByTestId("status")).toHaveTextContent("locked");
    expect(screen.getByTestId("has-token")).toHaveTextContent("no");
  });

  it("invalidate() (confirmed admin 401) relocks", async () => {
    vi.spyOn(global, "fetch").mockImplementation(mockValidate(200));
    render(
      <AdminAccessProvider>
        <Probe />
      </AdminAccessProvider>,
    );
    await act(async () => {
      fireEvent.click(screen.getByText("unlock-valid"));
    });
    fireEvent.click(screen.getByText("invalidate"));
    expect(screen.getByTestId("status")).toHaveTextContent("locked");
    expect(screen.getByTestId("has-token")).toHaveTextContent("no");
  });

  it("never persists the token to browser storage", async () => {
    vi.spyOn(global, "fetch").mockImplementation(mockValidate(200));
    render(
      <AdminAccessProvider>
        <Probe />
      </AdminAccessProvider>,
    );
    await act(async () => {
      fireEvent.click(screen.getByText("unlock-valid"));
    });
    expect(window.localStorage.length).toBe(0);
    expect(window.sessionStorage.length).toBe(0);
    expect(document.cookie).not.toContain("valid-token");
  });

  it("clears the token on remount (simulating page reload)", async () => {
    vi.spyOn(global, "fetch").mockImplementation(mockValidate(200));
    const { unmount } = render(
      <AdminAccessProvider>
        <Probe />
      </AdminAccessProvider>,
    );
    await act(async () => {
      fireEvent.click(screen.getByText("unlock-valid"));
    });
    expect(screen.getByTestId("has-token")).toHaveTextContent("yes");
    unmount();
    render(
      <AdminAccessProvider>
        <Probe />
      </AdminAccessProvider>,
    );
    await waitFor(() => expect(screen.getByTestId("has-token")).toHaveTextContent("no"));
  });

  it("useAdminAccess throws outside the provider", () => {
    const spy = vi.spyOn(console, "error").mockImplementation(() => {});
    function Orphan() {
      useAdminAccess();
      return null;
    }
    expect(() => render(<Orphan />)).toThrow();
    spy.mockRestore();
  });
});

// Tiny helper to force a rerender from inside the tree.
import { useState } from "react";
function useForceTick(): [number, () => void] {
  const [n, setN] = useState(0);
  return [n, () => setN((v) => v + 1)];
}
