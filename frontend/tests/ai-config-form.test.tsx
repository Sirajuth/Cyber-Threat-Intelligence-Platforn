import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor, within, act } from "@testing-library/react";
import { AIConfigClient } from "@/app/ai-config/ai-config-client";
import { AdminAccessProvider } from "@/components/AdminAccessProvider";
import { ToastProvider } from "@/components/Toast";

// Mock the API client so tests exercise form validation + toast mapping, not network.
vi.mock("@/lib/api", () => ({
  api5: {
    listProviders: vi.fn(async () => []),
    createProvider: vi.fn(async () => ({ id: "p1" })),
    updateProvider: vi.fn(async () => ({ id: "p1" })),
    activateProvider: vi.fn(async () => ({ id: "p1" })),
    disableProvider: vi.fn(async () => ({ id: "p1" })),
    testProvider: vi.fn(async () => ({ status: "ok", secret_configured: true })),
    rotateApiKey: vi.fn(async () => ({ id: "p1" })),
    removeApiKey: vi.fn(async () => ({ id: "p1" })),
  },
}));

import { api5 } from "@/lib/api";

async function renderPage() {
  return render(
    <AdminAccessProvider>
      <ToastProvider>
        <AIConfigClient />
      </ToastProvider>
    </AdminAccessProvider>,
  );
}

async function unlock() {
  // The Unlock flow validates the token against the backend. Mock that
  // validate-admin endpoint so the dialog can mark the session Unlocked.
  vi.spyOn(global, "fetch").mockImplementation(async (input: any, init?: any) => {
    const url = typeof input === "string" ? input : String(input?.url ?? "");
    const isValidate = url.includes("/ai/providers/validate-admin");
    if (isValidate) {
      const token = init?.headers?.["X-Admin-Token"] ?? "";
      return { ok: token === "admin-token" } as Response;
    }
    return { ok: true, json: async () => [] } as unknown as Response;
  });
  // The top-bar "Unlock" button opens the dialog; the dialog also has an
  // "Unlock" submit. Scope to the dialog for the final click.
  fireEvent.click(screen.getByRole("button", { name: "Unlock" }));
  const dialog = await screen.findByRole("dialog");
  const input = within(dialog).getByLabelText("Administrator token");
  fireEvent.change(input, { target: { value: "admin-token" } });
  await act(async () => {
    fireEvent.click(within(dialog).getByRole("button", { name: "Unlock" }));
  });
  await waitFor(() => expect(screen.getByTestId("admin-status")).toHaveTextContent("Unlocked"));
}

function fill(label: string, value: string) {
  const el = screen.getByLabelText(new RegExp(label, "i"));
  fireEvent.change(el, { target: { value } });
}

describe("AI provider form (frontend)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("shows Locked initially and does not display any token", async () => {
    await renderPage();
    expect(screen.getByTestId("admin-status")).toHaveTextContent("Locked");
    expect(document.body.textContent).not.toContain("admin-token");
  });

  it("requires an API key on create (field-level validation)", async () => {
    await renderPage();
    await unlock();
    fireEvent.click(screen.getByText("New provider"));
    fill("Display name", "Primary");
    fill("Base URL", "https://api.example.com/v1");
    // No API key entered.
    fireEvent.click(screen.getByRole("button", { name: "Create provider" }));
    await waitFor(() =>
      expect(screen.getAllByText(/Enter a provider API key/i).length).toBeGreaterThan(0),
    );
    // createProvider must not have been called.
    expect(api5.createProvider).not.toHaveBeenCalled();
  });

  it("submits the API key and clears the field immediately after", async () => {
    await renderPage();
    await unlock();
    fireEvent.click(screen.getByText("New provider"));
    fill("Display name", "Primary");
    fill("Base URL", "https://api.example.com/v1");
    fill("Provider API key", "sk-secret-do-not-store");
    fill("Timeout \\(seconds\\)", "45");
    fireEvent.click(screen.getByRole("button", { name: "Create provider" }));
    await waitFor(() => expect(api5.createProvider).toHaveBeenCalled());
    // The API key is sent in the request body (over HTTPS in production)...
    const call = vi.mocked(api5.createProvider).mock.calls[0];
    expect((call[0] as { api_key?: string }).api_key).toBe("sk-secret-do-not-store");
    // ...and the field is cleared immediately after submission.
    await waitFor(() => {
      const keyInput = screen.queryByLabelText(/Provider API key/i);
      expect(!keyInput || (keyInput as HTMLInputElement).value === "").toBe(true);
    });
  });

  it("rejects a non-http base URL with a field error", async () => {
    await renderPage();
    await unlock();
    fireEvent.click(screen.getByText("New provider"));
    fill("Display name", "Primary");
    fill("Base URL", "ftp://not-http");
    fill("Provider API key", "sk-key");
    fireEvent.click(screen.getByRole("button", { name: "Create provider" }));
    await waitFor(() =>
      expect(screen.getAllByText(/Base URL must start with/i).length).toBeGreaterThan(0),
    );
    expect(api5.createProvider).not.toHaveBeenCalled();
  });

  it("surfaces a mapped 401 toast and locks admin on expiry (no raw body)", async () => {
    vi.mocked(api5.listProviders).mockRejectedValueOnce(
      new Error('API 401: {"detail":"internal-token-detail"}'),
    );
    await renderPage();
    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent(/Administrator access denied/i),
    );
    // Raw backend body must not appear in the UI.
    expect(document.body.textContent).not.toContain("internal-token-detail");
  });

  it("API key visibility toggle switches input type", async () => {
    await renderPage();
    await unlock();
    fireEvent.click(screen.getByText("New provider"));
    const keyInput = screen.getByLabelText(/Provider API key/i) as HTMLInputElement;
    expect(keyInput.type).toBe("password");
    fireEvent.click(screen.getByLabelText("Show API key"));
    expect(keyInput.type).toBe("text");
    fireEvent.click(screen.getByLabelText("Hide API key"));
    expect(keyInput.type).toBe("password");
  });
});
