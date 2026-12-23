import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ConnectionsView } from "@/components/connections/connections-view";
import { ApiError } from "@/services/api";
import { connectionsService } from "@/services/connections";
import type { EmailConnection } from "@/types/api";

let search = "";
vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams(search) }));
vi.mock("@/services/connections", () => ({
  connectionsService: { list: vi.fn(), startGmailConnect: vi.fn(), disconnect: vi.fn(), refresh: vi.fn() },
}));
const assign = vi.fn();

function conn(overrides: Partial<EmailConnection> = {}): EmailConnection {
  return {
    id: "c1",
    provider: "gmail",
    provider_label: "Gmail",
    email_address: "owner@gmail.com",
    status: "connected",
    status_label: "Connected",
    granted_scopes: [],
    missing_scopes: [],
    needs_reconnect: false,
    connected_at: "2026-12-08T05:30:00Z",
    last_successful_sync: null,
    last_error: "",
    ...overrides,
  };
}

function renderView() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <ConnectionsView />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  search = "";
  Object.defineProperty(window, "location", { value: { ...window.location, assign }, writable: true });
});

describe("Email connections page", () => {
  it("shows an empty state", async () => {
    vi.mocked(connectionsService.list).mockResolvedValue({ count: 0, next: null, previous: null, results: [] });
    renderView();
    expect(await screen.findByText(/No Gmail accounts connected yet/)).toBeInTheDocument();
  });

  it("lists accounts with provider, status and date", async () => {
    vi.mocked(connectionsService.list).mockResolvedValue({
      count: 2,
      next: null,
      previous: null,
      results: [conn(), conn({ id: "c2", email_address: "second@gmail.com", status: "access_revoked", needs_reconnect: true })],
    });
    renderView();
    expect(await screen.findByText("owner@gmail.com")).toBeInTheDocument();
    expect(screen.getByText("Connected")).toBeInTheDocument();
    expect(screen.getByText("Access revoked")).toBeInTheDocument();
    expect(screen.getAllByText(/Gmail · connected/)).toHaveLength(2);
    expect(screen.getAllByRole("button", { name: "Reconnect" })).toHaveLength(1);
  });

  it("sends the browser to Google when Connect Gmail is pressed", async () => {
    vi.mocked(connectionsService.list).mockResolvedValue({ count: 0, next: null, previous: null, results: [] });
    vi.mocked(connectionsService.startGmailConnect).mockResolvedValue({
      authorization_url: "https://accounts.google.com/o/oauth2/v2/auth?x=1",
    });
    renderView();
    await userEvent.click(screen.getByRole("button", { name: "Connect Gmail" }));
    await vi.waitFor(() => expect(assign).toHaveBeenCalledWith("https://accounts.google.com/o/oauth2/v2/auth?x=1"));
  });

  it("shows a clear error when Google sign-in is not configured", async () => {
    vi.mocked(connectionsService.list).mockResolvedValue({ count: 0, next: null, previous: null, results: [] });
    vi.mocked(connectionsService.startGmailConnect).mockRejectedValue(
      new ApiError(503, {
        error: { code: "provider_not_configured", message: "Google sign-in is not set up yet.", details: {} },
      }),
    );
    renderView();
    await userEvent.click(screen.getByRole("button", { name: "Connect Gmail" }));
    expect(await screen.findByText("Google sign-in is not set up yet.")).toBeInTheDocument();
  });

  it("asks before disconnecting", async () => {
    vi.mocked(connectionsService.list).mockResolvedValue({ count: 1, next: null, previous: null, results: [conn()] });
    vi.mocked(connectionsService.disconnect).mockResolvedValue(undefined);
    renderView();
    const row = (await screen.findByText("owner@gmail.com")).closest("li")!;
    await userEvent.click(within(row).getByRole("button", { name: "Disconnect" }));
    expect(connectionsService.disconnect).not.toHaveBeenCalled();
    await userEvent.click(within(row).getByRole("button", { name: "Yes, disconnect" }));
    await vi.waitFor(() => expect(vi.mocked(connectionsService.disconnect).mock.calls[0][0]).toBe("c1"));
  });

  it.each([
    ["connected", "Your Gmail account is connected."],
    ["denied", "You cancelled on Google's page, so nothing was connected."],
    ["invalid_state", "That sign-in link expired or was already used. Please press Connect Gmail again."],
    ["something_new", "We could not connect your Gmail account. Please try again."],
  ])("shows the message for result=%s", async (result, text) => {
    search = `result=${result}`;
    vi.mocked(connectionsService.list).mockResolvedValue({ count: 0, next: null, previous: null, results: [] });
    renderView();
    expect(await screen.findByText(text)).toBeInTheDocument();
  });
});
