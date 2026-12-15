import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { HelpButton, HelpTrigger } from "./HelpButton";

describe("HelpButton", () => {
  it("shows default crisis resources even when the server is unreachable", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("offline")));
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <HelpButton />
      </QueryClientProvider>,
    );
    await userEvent.click(screen.getByRole("button", { name: "도움 받기" }));
    expect(await screen.findByText("1577-0199")).toBeInTheDocument();
    expect(screen.getByText("109")).toBeInTheDocument();
    expect(screen.getByText("119")).toBeInTheDocument();
    vi.unstubAllGlobals();
  });

  it("keeps the dialog but hides the floating button where the screen has its own trigger", async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("offline")));
    render(
      <QueryClientProvider client={qc}>
        <HelpButton placement="inline" />
        <HelpTrigger />
      </QueryClientProvider>,
    );
    const buttons = screen.getAllByRole("button", { name: /도움 받기/ });
    expect(buttons).toHaveLength(1); // 화면 안 버튼만
    await userEvent.click(buttons[0]);
    expect(await screen.findByText("109")).toBeInTheDocument();
    vi.unstubAllGlobals();
  });
});
