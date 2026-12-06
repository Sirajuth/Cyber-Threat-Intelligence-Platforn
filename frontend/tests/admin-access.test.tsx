import { describe, expect, it, vi } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { AdminAccessProvider, useAdminAccess } from "@/components/AdminAccessProvider";

function Probe() {
  const admin = useAdminAccess();
  return (
    <div>
      <span data-testid="status">{admin.status}</span>
      <span data-testid="has-token">{admin.token ? "yes" : "no"}</span>
      <button onClick={() => admin.setToken("tok_abc")}>set</button>
      <button onClick={() => admin.clear()}>clear</button>
    </div>
  );
}

describe("AdminAccessProvider (administrator token handling)", () => {
  it("starts locked with no token in memory", () => {
    render(
      <AdminAccessProvider>
        <Probe />
      </AdminAccessProvider>,
    );
    expect(screen.getByTestId("status")).toHaveTextContent("locked");
    expect(screen.getByTestId("has-token")).toHaveTextContent("no");
  });

  it("becomes unlocked after the operator sets a token", () => {
    render(
      <AdminAccessProvider>
        <Probe />
      </AdminAccessProvider>,
    );
    fireEvent.click(screen.getByText("set"));
    expect(screen.getByTestId("status")).toHaveTextContent("unlocked");
    expect(screen.getByTestId("has-token")).toHaveTextContent("yes");
  });

  it("clear() locks and drops the in-memory token", () => {
    render(
      <AdminAccessProvider>
        <Probe />
      </AdminAccessProvider>,
    );
    fireEvent.click(screen.getByText("set"));
    fireEvent.click(screen.getByText("clear"));
    expect(screen.getByTestId("status")).toHaveTextContent("locked");
    expect(screen.getByTestId("has-token")).toHaveTextContent("no");
  });

  it("never persists the token to browser storage", () => {
    render(
      <AdminAccessProvider>
        <Probe />
      </AdminAccessProvider>,
    );
    fireEvent.click(screen.getByText("set"));
    // The token must not appear in any web-storage mechanism.
    expect(window.localStorage.getItem("token")).toBeNull();
    expect(window.sessionStorage.getItem("token")).toBeNull();
    expect(document.cookie).not.toContain("tok_abc");
    expect(window.localStorage.length).toBe(0);
    expect(window.sessionStorage.length).toBe(0);
  });

  it("clears the token on remount (simulating page reload)", async () => {
    const { unmount } = render(
      <AdminAccessProvider>
        <Probe />
      </AdminAccessProvider>,
    );
    fireEvent.click(screen.getByText("set"));
    expect(screen.getByTestId("has-token")).toHaveTextContent("yes");
    unmount();
    // Fresh mount simulates a reload: no persisted token to restore.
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
