import { describe, expect, it, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { ToastProvider, useToast } from "@/components/Toast";

function Trigger({ onError }: { onError?: () => void }) {
  const toast = useToast();
  return (
    <div>
      <button onClick={() => toast.success("Saved successfully")}>ok</button>
      <button onClick={() => toast.error("Administrator access denied")}>err</button>
      <button onClick={onError}>other</button>
    </div>
  );
}

describe("ToastProvider", () => {
  it("renders a success toast and dismisses it", () => {
    render(
      <ToastProvider>
        <Trigger />
      </ToastProvider>,
    );
    fireEvent.click(screen.getByText("ok"));
    expect(screen.getByRole("status")).toHaveTextContent("Saved successfully");
    fireEvent.click(screen.getByLabelText("Dismiss notification"));
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("renders an error toast with role=alert", () => {
    render(
      <ToastProvider>
        <Trigger />
      </ToastProvider>,
    );
    fireEvent.click(screen.getByText("err"));
    expect(screen.getByRole("alert")).toHaveTextContent("Administrator access denied");
  });

  it("useToast throws outside the provider", () => {
    const spy = vi.spyOn(console, "error").mockImplementation(() => {});
    function Orphan() {
      useToast();
      return null;
    }
    expect(() => render(<Orphan />)).toThrow();
    spy.mockRestore();
  });
});
