import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  DashboardSummary,
  monthLabel,
  thisMonth,
} from "@/components/dashboard/summary";
import {
  AutoImportCard,
  resultText,
} from "@/components/documents/auto-import-card";
import { ReviewPanel } from "@/components/documents/review-panel";
import { documentsService } from "@/services/documents";
import type { DashboardData, ExtractedData, Extraction } from "@/types/api";

vi.mock("@/hooks/useAuth", () => ({
  useCurrentUser: () => ({ data: { full_name: "Test User" } }),
}));
vi.mock("@/hooks/useConnections", () => ({
  useConnectionSummary: () => ({ data: { active: 1 } }),
}));
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn() }),
  usePathname: () => "/",
}));
vi.mock("@/services/documents", () => ({
  documentsService: {
    dashboard: vi.fn(),
    autoImport: vi.fn(),
    saveAutoImport: vi.fn(),
    runAutoImport: vi.fn(),
    extraction: vi.fn(),
    saveExtraction: vi.fn(),
    setCountry: vi.fn(),
  },
}));

function wrap(ui: ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

beforeEach(() => vi.clearAllMocks());

const board: DashboardData = {
  month: "2026-12",
  totals: {
    purchases: 18366,
    sales: 27140,
    gst_paid: 2166,
    gst_collected: 4140,
    net_gst: 1974,
    receipts: 18366,
    unknown_invoices: 0,
  },
  counts: {
    purchase_invoice: 1,
    sales_invoice: 1,
    invoice: 0,
    payment_receipt: 1,
  },
  status_counts: { needs_review: 3, approved: 0, failed: 0, in_progress: 0 },
  top_vendors: [{ name: "Sunrise Stationery", total: 18366 }],
  top_customers: [{ name: "Bluewave Retail", total: 27140 }],
  months: [
    "2026-07",
    "2026-08",
    "2026-09",
    "2026-10",
    "2026-11",
    "2026-12",
  ].map((m) => ({
    month: m,
    purchases: m === "2026-12" ? 18366 : 0,
    sales: m === "2026-12" ? 27140 : 0,
  })),
};

describe("Dashboard", () => {
  it("shows month totals, GST, top vendors and a chart with hover", async () => {
    vi.mocked(documentsService.dashboard).mockResolvedValue(board);
    wrap(<DashboardSummary />);
    expect((await screen.findAllByText("₹18,366")).length).toBeGreaterThan(0);
    expect(screen.getAllByText("₹27,140").length).toBeGreaterThan(0);
    expect(
      screen.getByText("GST to pay (sales − purchases)"),
    ).toBeInTheDocument();
    expect(screen.getByText("₹1,974")).toBeInTheDocument();
    expect(screen.getByText("Sunrise Stationery")).toBeInTheDocument();
    expect(screen.getByText(/3 documents need your check/)).toBeInTheDocument();
    const hits = screen.getAllByTestId("month-hit");
    expect(hits).toHaveLength(6);
    await userEvent.hover(hits[5]);
    expect(screen.getByRole("tooltip")).toHaveTextContent("Sales ₹27,140");
  });

  it("changes month", async () => {
    vi.mocked(documentsService.dashboard).mockResolvedValue(board);
    wrap(<DashboardSummary />);
    await screen.findAllByText("₹18,366");
    const input = screen.getByLabelText("Month");
    fireEvent.change(input, { target: { value: "2026-11" } });
    await waitFor(() =>
      expect(vi.mocked(documentsService.dashboard).mock.calls.at(-1)?.[0]).toBe(
        "2026-11",
      ),
    );
  });

  it("formats months", () => {
    expect(thisMonth(new Date(2026, 0, 5))).toBe("2026-01");
    expect(monthLabel("2026-12")).toMatch(/December 2026/);
  });
});

describe("Auto-import", () => {
  it("switches on and finds invoices now", async () => {
    vi.mocked(documentsService.autoImport).mockResolvedValue({
      enabled: false,
      days_back: 30,
      last_run_at: null,
      last_result: {},
    });
    vi.mocked(documentsService.saveAutoImport).mockResolvedValue({
      enabled: true,
      days_back: 30,
      last_run_at: null,
      last_result: {},
    });
    vi.mocked(documentsService.runAutoImport).mockResolvedValue({
      checked: 4,
      imported: 3,
      duplicates: 1,
      skipped: 0,
      error: "",
    });
    wrap(<AutoImportCard />);
    const sw = await screen.findByRole("switch", { name: "Auto-import on" });
    await userEvent.click(sw);
    expect(vi.mocked(documentsService.saveAutoImport).mock.calls[0][0]).toEqual(
      { enabled: true, days_back: 30 },
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Find invoices now" }),
    );
    expect(
      await screen.findByText(
        "Checked 4 new emails, imported 3 file(s), 1 already imported.",
      ),
    ).toBeInTheDocument();
  });

  it("explains results", () => {
    expect(resultText({ checked: 0, imported: 0 })).toBe(
      "No new invoice emails found.",
    );
    expect(resultText({ error: "No connected Gmail account." })).toBe(
      "No connected Gmail account.",
    );
  });
});

const values: ExtractedData = {
  doc_type: "invoice",
  number: "GPH-2026-0733",
  date: null,
  due_date: null,
  seller_name: "Greenleaf",
  seller_gstin: null,
  buyer_name: null,
  buyer_gstin: null,
  place_of_supply: null,
  currency: "INR",
  against_invoice: null,
  payment_mode: null,
  payment_reference: null,
  taxable_value: 5150,
  cgst: 463.5,
  sgst: 463.5,
  igst: null,
  cess: null,
  round_off: null,
  total: 6077,
  line_items: [],
};

describe("Values to check", () => {
  it("puts unsure and missing values in yellow at the top", async () => {
    const found: Extraction = {
      data: values,
      machine_data: values,
      warnings: [],
      confidence: { total: 0.41, number: 0.97 },
      uncertain: {},
      originals: {},
      language: "en",
      country: "IN",
      country_confidence: 0.9,
      country_reasons: ["seller tax ID: GSTIN 27AAKFS9876Q1ZT (India)"],
      country_by_user: false,
      country_choices: [
        { code: "DE", name: "Germany" },
        { code: "IN", name: "India" },
      ],
      edited: false,
      approved_at: null,
      document_type: "purchase_invoice",
      status: "needs_review",
      updated_at: "2026-12-08T06:00:00Z",
    };
    vi.mocked(documentsService.extraction).mockResolvedValue(found);
    wrap(<ReviewPanel id="d1" status="needs_review" />);
    const list = await screen.findByRole("list", { name: "Values to check" });
    expect(list).toHaveTextContent(
      "Total: the scan was hard to read (41% sure)",
    );
    expect(list).toHaveTextContent("Date: not found, please type it");
    expect(list).not.toHaveTextContent("Number");
    expect(screen.getByLabelText("Total")).toHaveAttribute(
      "data-check",
      "true",
    );
    expect(screen.getByLabelText("Number")).not.toHaveAttribute("data-check");

    // Correcting the value takes it off the list.
    await userEvent.clear(screen.getByLabelText("Total"));
    await userEvent.type(screen.getByLabelText("Total"), "6077.00");
    expect(
      screen.getByRole("list", { name: "Values to check" }),
    ).not.toHaveTextContent("Total");
    expect(screen.getByLabelText("Type")).toHaveValue("purchase_invoice");
  });
});

describe("Language and country (L3)", () => {
  const german: Extraction = {
    data: { ...values, date: "2026-04-03", currency: "EUR" },
    machine_data: { ...values, date: "2026-04-03", currency: "EUR" },
    warnings: [],
    confidence: {},
    uncertain: {
      date: "'03/04/2026' can be day/month or month/day; read as 2026-04-03",
      country:
        "Country not sure: the signs disagree (Germany / Austria). Please choose it.",
    },
    originals: { number: { label: "Rechnungsnummer", value: "GPH-2026-0733" } },
    language: "de",
    country: "",
    country_confidence: 0.4,
    country_reasons: [],
    country_by_user: false,
    country_choices: [
      { code: "AT", name: "Austria" },
      { code: "DE", name: "Germany" },
    ],
    edited: false,
    approved_at: null,
    document_type: "invoice",
    status: "needs_review",
    updated_at: "2026-12-15T06:00:00Z",
  };

  it("marks dates that can be read two ways and an unsure country, and lets the user choose", async () => {
    vi.mocked(documentsService.extraction).mockResolvedValue(german);
    const chosen = {
      ...german,
      country: "AT",
      country_by_user: true,
      uncertain: {},
    };
    vi.mocked(documentsService.setCountry).mockResolvedValue(chosen);
    wrap(<ReviewPanel id="d1" status="needs_review" />);
    const list = await screen.findByRole("list", { name: "Values to check" });
    expect(list).toHaveTextContent(
      "Date: '03/04/2026' can be day/month or month/day",
    );
    expect(list).toHaveTextContent("Country: Country not sure");
    expect(screen.getByLabelText("Date")).toHaveAttribute("data-check", "true");
    expect(screen.getByText("German")).toBeInTheDocument();
    expect(screen.getByLabelText("Country")).toHaveValue("");

    vi.mocked(documentsService.extraction).mockResolvedValue(chosen); // what the server sends after saving
    await userEvent.selectOptions(screen.getByLabelText("Country"), "AT");
    await waitFor(() =>
      expect(documentsService.setCountry).toHaveBeenCalledWith("d1", "AT"),
    );
    expect(await screen.findByText("Chosen by you.")).toBeInTheDocument();
  });

  it("takes a corrected date off the list", async () => {
    vi.mocked(documentsService.extraction).mockResolvedValue({
      ...german,
      country: "DE",
      uncertain: { date: german.uncertain.date },
    });
    wrap(<ReviewPanel id="d1" status="needs_review" />);
    await screen.findByRole("list", { name: "Values to check" });
    await userEvent.clear(screen.getByLabelText("Date"));
    await userEvent.type(screen.getByLabelText("Date"), "2026-03-04");
    expect(screen.queryByText(/can be day\/month/)).not.toBeInTheDocument();
  });
});
