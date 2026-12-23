import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { displayName, InboxView } from "@/components/inbox/inbox-view";
import { ApiError } from "@/services/api";
import { connectionsService } from "@/services/connections";
import type { EmailConnection, MessagePage } from "@/types/api";

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(""),
  useRouter: () => ({ replace: vi.fn() }),
  usePathname: () => "/inbox",
}));
vi.mock("@/services/connections", () => ({
  connectionsService: { list: vi.fn(), messages: vi.fn(), startGmailConnect: vi.fn() },
}));

const account: EmailConnection = {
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
};

function page(n: number, next: string | null): MessagePage {
  return {
    next_page_token: next,
    result_size_estimate: 50,
    results: [
      {
        message_id: `m${n}`,
        thread_id: `t${n}`,
        sender: `Vendor ${n} <v${n}@example.com>`,
        to: "owner@gmail.com",
        subject: `Invoice ${n}`,
        received_at: "2026-12-08T05:00:00Z",
        snippet: "Please find attached",
        is_unread: n === 1,
        has_attachments: n === 1,
      },
    ],
  };
}

function renderView() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <InboxView />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(connectionsService.list).mockResolvedValue({ count: 1, next: null, previous: null, results: [account] });
});

describe("Inbox preview", () => {
  it("shows sender, subject, snippet and date", async () => {
    vi.mocked(connectionsService.messages).mockResolvedValue(page(1, null));
    renderView();
    expect(await screen.findByText("Vendor 1")).toBeInTheDocument();
    expect(screen.getByText("Invoice 1")).toBeInTheDocument();
    expect(screen.getByText(/Please find attached/)).toBeInTheDocument();
    expect(connectionsService.messages).toHaveBeenCalledWith("c1", { pageToken: undefined, q: "" });
  });

  it("pages forward and back with Gmail page tokens", async () => {
    vi.mocked(connectionsService.messages).mockImplementation(async (_id, { pageToken }) =>
      pageToken === "p2" ? page(2, null) : page(1, "p2"),
    );
    renderView();
    await screen.findByText("Invoice 1");
    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(await screen.findByText("Invoice 2")).toBeInTheDocument();
    expect(screen.getByText("Page 2")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Next" })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Previous" }));
    expect(await screen.findByText("Invoice 1")).toBeInTheDocument();
  });

  it("searches", async () => {
    vi.mocked(connectionsService.messages).mockResolvedValue(page(1, null));
    renderView();
    await screen.findByText("Invoice 1");
    await userEvent.type(screen.getByLabelText("Search emails"), "invoice");
    await userEvent.click(screen.getByRole("button", { name: "Search" }));
    await vi.waitFor(() =>
      expect(connectionsService.messages).toHaveBeenLastCalledWith("c1", { pageToken: undefined, q: "invoice" }),
    );
  });

  it("offers to allow Gmail access when permission is missing", async () => {
    vi.mocked(connectionsService.messages).mockRejectedValue(
      new ApiError(409, {
        error: { code: "authorization_required", message: "Please allow Gmail read access for this account.", details: {} },
      }),
    );
    renderView();
    expect(await screen.findByText("Please allow Gmail read access for this account.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Allow Gmail access" })).toBeInTheDocument();
  });

  it("asks to connect an account first when there is none", async () => {
    vi.mocked(connectionsService.list).mockResolvedValue({ count: 0, next: null, previous: null, results: [] });
    renderView();
    expect(await screen.findByText(/Connect a Gmail account first/)).toBeInTheDocument();
  });
});

describe("displayName", () => {
  it("shows the name part of an address", () => {
    expect(displayName('"Acme Billing" <billing@acme.com>')).toBe("Acme Billing");
    expect(displayName("billing@acme.com")).toBe("billing@acme.com");
  });
});
