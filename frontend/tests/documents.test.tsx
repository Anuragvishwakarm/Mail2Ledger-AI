import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  confidenceLevel,
  DocumentDetail,
} from "@/components/documents/document-detail";
import { DocumentsView } from "@/components/documents/documents-view";
import { toNumber } from "@/components/documents/review-panel";
import { buildQuery, InboxView } from "@/components/inbox/inbox-view";
import { defaultChoice, formatSize } from "@/components/inbox/import-panel";
import { connectionsService } from "@/services/connections";
import { documentsService } from "@/services/documents";
import type {
  DocumentItem,
  EmailConnection,
  ExtractedData,
  Extraction,
  MessagePreview,
} from "@/types/api";

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(""),
  useRouter: () => ({ replace: vi.fn() }),
  usePathname: () => "/inbox",
}));
vi.mock("@/services/connections", () => ({
  connectionsService: {
    list: vi.fn(),
    messages: vi.fn(),
    startGmailConnect: vi.fn(),
  },
}));
vi.mock("@/services/documents", () => ({
  documentsService: {
    list: vi.fn(),
    get: vi.fn(),
    text: vi.fn(),
    retry: vi.fn(),
    pageImage: vi.fn(),
    remove: vi.fn(),
    download: vi.fn(),
    messagePreview: vi.fn(),
    importFiles: vi.fn(),
    extraction: vi.fn(),
    saveExtraction: vi.fn(),
    approveMany: vi.fn(),
    exportFile: vi.fn(),
  },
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

const preview: MessagePreview = {
  message_id: "m1",
  sender: "Vendor <billing@vendor.example>",
  subject: "Invoice INV-001",
  received_at: "2026-12-08T05:00:00Z",
  attachments: [
    {
      part_id: "2",
      filename: "invoice.pdf",
      mime_type: "application/pdf",
      size: 2048,
      supported: true,
      reason: "",
      imported: false,
    },
    {
      part_id: "3",
      filename: "old.pdf",
      mime_type: "application/pdf",
      size: 2048,
      supported: true,
      reason: "",
      imported: true,
    },
    {
      part_id: "4",
      filename: "notes.docx",
      mime_type: "application/msword",
      size: 900,
      supported: false,
      reason: "Only PDF and image files (JPG, PNG, TIFF, WEBP) can be read.",
      imported: false,
    },
  ],
  body: { available: true, mime_type: "text/html", imported: false },
};

const doc: DocumentItem = {
  id: "d1",
  status: "waiting",
  status_label: "Waiting",
  document_type: "unknown",
  document_type_label: "Not known yet",
  page_count: null,
  text_method: "",
  text_method_label: "Not read yet",
  note: "",
  can_retry: false,
  summary: null,
  error_message: "",
  kind: "pdf",
  filename: "invoice.pdf",
  mime_type: "application/pdf",
  size_bytes: 2048,
  email_from: "Vendor <billing@vendor.example>",
  email_subject: "Invoice INV-001",
  email_received_at: "2026-12-08T05:00:00Z",
  account_email: "owner@gmail.com",
  created_at: "2026-12-08T06:00:00Z",
  updated_at: "2026-12-08T06:00:00Z",
};

function wrap(ui: ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(connectionsService.list).mockResolvedValue({
    count: 1,
    next: null,
    previous: null,
    results: [account],
  });
  vi.mocked(connectionsService.messages).mockResolvedValue({
    next_page_token: null,
    result_size_estimate: 1,
    results: [
      {
        message_id: "m1",
        thread_id: "t1",
        sender: "Vendor <billing@vendor.example>",
        to: "owner@gmail.com",
        subject: "Invoice INV-001",
        received_at: "2026-12-08T05:00:00Z",
        snippet: "Please find attached",
        is_unread: false,
        has_attachments: true,
      },
    ],
  });
});

describe("Choosing emails to read", () => {
  it("selects an email, shows its attachments and saves the ticked ones", async () => {
    vi.mocked(documentsService.messagePreview).mockResolvedValue(preview);
    vi.mocked(documentsService.importFiles).mockResolvedValue({
      imported: 1,
      duplicates: 0,
      skipped: 0,
      items: [
        {
          part_id: "2",
          filename: "invoice.pdf",
          result: "imported",
          reason: "",
          document_id: "d1",
        },
      ],
    });
    wrap(<InboxView />);
    const readButton = await screen.findByRole("button", {
      name: "Read selected",
    });
    expect(readButton).toBeDisabled();
    expect(
      await screen.findByRole("img", { name: "Has attachments" }),
    ).toBeInTheDocument();

    await userEvent.click(
      screen.getByLabelText("Select email: Invoice INV-001"),
    );
    expect(screen.getByText("1 selected")).toBeInTheDocument();
    await userEvent.click(readButton);

    const panel = await screen.findByRole("region", {
      name: "Choose files to read",
    });
    const pdf = await within(panel).findByLabelText(/invoice\.pdf/);
    expect(pdf).toBeChecked();
    expect(within(panel).getByLabelText(/old\.pdf/)).toBeDisabled();
    expect(within(panel).getByLabelText(/notes\.docx/)).toBeDisabled();
    expect(
      within(panel).getByText(/Only PDF and image files/),
    ).toBeInTheDocument();
    expect(
      within(panel).getByLabelText(/Also read the email text/),
    ).not.toBeChecked();

    await userEvent.click(
      within(panel).getByRole("button", { name: "Save 1 file" }),
    );
    expect(documentsService.importFiles).toHaveBeenCalledWith({
      connection_id: "c1",
      message_id: "m1",
      part_ids: ["2"],
      include_body: false,
    });
    expect(await screen.findByText("1 file saved")).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Go to Documents" }),
    ).toHaveAttribute("href", "/documents");
  });

  it("filters to emails with PDF or image attachments", async () => {
    wrap(<InboxView />);
    await screen.findByText("Invoice INV-001");
    await userEvent.click(
      screen.getByLabelText("Only emails with PDF or image attachments"),
    );
    await vi.waitFor(() =>
      expect(connectionsService.messages).toHaveBeenLastCalledWith("c1", {
        pageToken: undefined,
        q: expect.stringContaining("has:attachment"),
      }),
    );
  });

  it("builds the Gmail search and default choices", () => {
    expect(buildQuery("", false)).toBe("");
    expect(buildQuery("invoice", true)).toMatch(
      /^invoice has:attachment \{filename:pdf/,
    );
    expect(defaultChoice(preview)).toEqual({ parts: ["2"], body: false });
    expect(defaultChoice({ ...preview, attachments: [] })).toEqual({
      parts: [],
      body: true,
    });
    const allSaved = preview.attachments.map((a) => ({ ...a, imported: true }));
    expect(defaultChoice({ ...preview, attachments: allSaved })).toEqual({
      parts: [],
      body: false,
    });
    expect(formatSize(2048)).toBe("2 KB");
    expect(formatSize(3 * 1024 * 1024)).toBe("3.0 MB");
  });
});

describe("Documents page", () => {
  it("lists documents with status and downloads one", async () => {
    vi.mocked(documentsService.list).mockResolvedValue({
      count: 1,
      next: null,
      previous: null,
      results: [doc],
    });
    wrap(<DocumentsView />);
    expect(await screen.findByText("invoice.pdf")).toBeInTheDocument();
    expect(screen.getByRole("table")).toHaveTextContent("Waiting");
    expect(screen.getByText("Invoice INV-001")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Download" }));
    expect(documentsService.download).toHaveBeenCalledWith(doc);
  });

  it("asks to confirm before deleting", async () => {
    vi.mocked(documentsService.list).mockResolvedValue({
      count: 1,
      next: null,
      previous: null,
      results: [doc],
    });
    vi.mocked(documentsService.remove).mockResolvedValue(undefined);
    wrap(<DocumentsView />);
    await userEvent.click(
      await screen.findByRole("button", { name: "Delete" }),
    );
    expect(documentsService.remove).not.toHaveBeenCalled();
    await userEvent.click(
      screen.getByRole("button", { name: "Confirm delete" }),
    );
    await vi.waitFor(() =>
      expect(vi.mocked(documentsService.remove).mock.calls[0][0]).toBe("d1"),
    );
  });

  it("filters by status", async () => {
    vi.mocked(documentsService.list).mockResolvedValue({
      count: 0,
      next: null,
      previous: null,
      results: [],
    });
    wrap(<DocumentsView />);
    expect(await screen.findByText(/No documents yet/)).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Status"), "failed");
    await vi.waitFor(() =>
      expect(documentsService.list).toHaveBeenLastCalledWith({
        page: 1,
        status: "failed",
        kind: "",
      }),
    );
    expect(
      await screen.findByText("No documents match these filters."),
    ).toBeInTheDocument();
  });
});

describe("Document page", () => {
  beforeEach(() => {
    URL.createObjectURL = vi.fn(() => "blob:page-1");
    URL.revokeObjectURL = vi.fn();
  });

  it("shows the page picture with word boxes and the text found", async () => {
    vi.mocked(documentsService.get).mockResolvedValue({
      ...doc,
      status: "text_ready",
      status_label: "Text ready",
      page_count: 1,
      text_method: "pdf_text",
    });
    vi.mocked(documentsService.text).mockResolvedValue([
      {
        page_number: 1,
        method: "pdf_text",
        method_label: "Text from the PDF",
        width: 595,
        height: 842,
        mean_confidence: 1,
        text: "Invoice No: SST-0418\nGrand Total 18,366.00",
        words: [
          { t: "Invoice", b: [0.1, 0.1, 0.2, 0.12], c: 1 },
          { t: "SST-0418", b: [0.6, 0.1, 0.7, 0.12], c: 1 },
        ],
        layout: {
          version: 1,
          blocks: [
            {
              kind: "text",
              box: [0.1, 0.1, 0.7, 0.12],
              text: "Invoice No: SST-0418",
            },
            {
              kind: "table",
              box: [0.1, 0.3, 0.9, 0.5],
              text: "# | Description",
            },
          ],
          fields: [
            {
              key: "Invoice No",
              value: "SST-0418",
              label: "invoice no",
              row: 0,
              key_box: [0.1, 0.1, 0.2, 0.12],
              value_box: [0.6, 0.1, 0.7, 0.12],
            },
            {
              key: "Grand Total (INR)",
              value: "18,366.00",
              label: "grand total inr",
              row: 5,
              key_box: null,
              value_box: null,
            },
          ],
          tables: [
            {
              box: [0.1, 0.3, 0.9, 0.5],
              header: ["#", "Description", "Amount"],
              header_labels: [],
              rows: [["1", "A4 Copier Paper", "12,500.00"]],
            },
          ],
        },
      },
    ]);
    vi.mocked(documentsService.pageImage).mockResolvedValue(
      new Blob(["png"], { type: "image/png" }),
    );
    wrap(<DocumentDetail id="d1" />);
    // Labels and values first
    expect(await screen.findByText("18,366.00")).toBeInTheDocument();
    expect(
      screen.getByRole("tab", { name: "Labels and values (2)" }),
    ).toHaveAttribute("aria-selected", "true");
    expect(
      screen.getByText(/Text from the PDF · 2 words with positions/),
    ).toBeInTheDocument();
    expect(await screen.findByAltText("Page 1")).toHaveAttribute(
      "src",
      "blob:page-1",
    );
    const boxes = screen.getAllByTestId("word-box");
    expect(boxes).toHaveLength(2);
    expect(boxes[1]).toHaveStyle({ left: "60%", top: "10%" });

    // Hovering a pair shows where its value is on the page
    await userEvent.hover(screen.getAllByTestId("field-row")[0]);
    expect(screen.getByTestId("value-highlight")).toHaveStyle({ left: "60%" });
    await userEvent.unhover(screen.getAllByTestId("field-row")[0]);
    expect(screen.queryByTestId("value-highlight")).not.toBeInTheDocument();

    // Tables and text tabs
    await userEvent.click(screen.getByRole("tab", { name: "Tables (1)" }));
    expect(screen.getByRole("table", { name: "Table 1" })).toHaveTextContent(
      "A4 Copier Paper",
    );
    await userEvent.click(screen.getByRole("tab", { name: "Text" }));
    expect(screen.getByText(/Grand Total 18,366.00/)).toBeInTheDocument();

    // Overlay choices
    const show = screen.getByLabelText("Show on page");
    await userEvent.selectOptions(show, "blocks");
    expect(screen.getAllByTestId("block-box")).toHaveLength(2);
    expect(screen.queryAllByTestId("word-box")).toHaveLength(0);
    await userEvent.selectOptions(show, "tables");
    expect(screen.getAllByTestId("table-box")).toHaveLength(1);
    await userEvent.selectOptions(show, "none");
    expect(screen.queryAllByTestId("table-box")).toHaveLength(0);
  });

  it("explains scans and offers retry for failed documents", async () => {
    vi.mocked(documentsService.get).mockResolvedValue({
      ...doc,
      status: "failed",
      status_label: "Failed",
      error_message:
        "This PDF is protected with a password, so it cannot be read.",
    });
    vi.mocked(documentsService.text).mockResolvedValue([]);
    vi.mocked(documentsService.pageImage).mockResolvedValue(new Blob(["png"]));
    vi.mocked(documentsService.retry).mockResolvedValue({
      ...doc,
      status: "waiting",
    });
    wrap(<DocumentDetail id="d1" />);
    expect(
      await screen.findByText(/protected with a password/),
    ).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(vi.mocked(documentsService.retry).mock.calls[0][0]).toBe("d1");
  });

  it("offers Read again for a document stuck on Reading", async () => {
    vi.mocked(documentsService.get).mockResolvedValue({
      ...doc,
      status: "reading",
      status_label: "Reading",
      can_retry: true,
      note: "This has not moved for a few minutes. Check the worker window is open, or press Read again.",
    });
    vi.mocked(documentsService.text).mockResolvedValue([]);
    vi.mocked(documentsService.pageImage).mockResolvedValue(new Blob(["png"]));
    vi.mocked(documentsService.retry).mockResolvedValue({
      ...doc,
      status: "waiting",
    });
    wrap(<DocumentDetail id="d1" />);
    expect(await screen.findByText(/has not moved/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Read again" }));
    expect(vi.mocked(documentsService.retry).mock.calls[0][0]).toBe("d1");
  });

  it("shows email text without a page picture", async () => {
    vi.mocked(documentsService.get).mockResolvedValue({
      ...doc,
      kind: "email_body",
      filename: "email-text.html",
      status: "text_ready",
      status_label: "Text ready",
    });
    vi.mocked(documentsService.text).mockResolvedValue([
      {
        page_number: 1,
        method: "email_text",
        method_label: "Text from the email",
        width: 0,
        height: 0,
        mean_confidence: null,
        text: "Item | Amount",
        words: [],
        layout: {},
      },
    ]);
    wrap(<DocumentDetail id="d1" />);
    expect(await screen.findByText("Item | Amount")).toBeInTheDocument();
    expect(
      screen.queryByRole("region", { name: "Page picture" }),
    ).not.toBeInTheDocument();
    expect(documentsService.pageImage).not.toHaveBeenCalled();
  });
});

describe("OCR confidence", () => {
  beforeEach(() => {
    URL.createObjectURL = vi.fn(() => "blob:page-1");
  });

  it("colours OCR words by confidence and shows the average", async () => {
    vi.mocked(documentsService.get).mockResolvedValue({
      ...doc,
      kind: "image",
      filename: "scan.jpg",
      status: "text_ready",
      status_label: "Text ready",
      page_count: 1,
      text_method: "ocr",
    });
    vi.mocked(documentsService.text).mockResolvedValue([
      {
        page_number: 1,
        method: "ocr",
        method_label: "OCR",
        width: 1600,
        height: 2200,
        mean_confidence: 0.7,
        text: "GRAND TOTAL 6,077.00",
        words: [
          { t: "GRAND", b: [0.1, 0.1, 0.2, 0.12], c: 0.99 },
          { t: "TOTAL", b: [0.21, 0.1, 0.3, 0.12], c: 0.7 },
          { t: "6,077.00", b: [0.8, 0.1, 0.9, 0.12], c: 0.3 },
        ],
        layout: {},
      },
    ]);
    vi.mocked(documentsService.pageImage).mockResolvedValue(new Blob(["png"]));
    wrap(<DocumentDetail id="d1" />);
    expect(
      await screen.findByText(/average confidence 70%/),
    ).toBeInTheDocument();
    await screen.findByAltText("Page 1");
    const levels = screen
      .getAllByTestId("word-box")
      .map((b) => b.getAttribute("data-confidence"));
    expect(levels).toEqual(["sure", "check", "unsure"]);
  });

  it("treats PDF text as exact", () => {
    expect(confidenceLevel("pdf_text", 0.1)).toBe("exact");
    expect(confidenceLevel("ocr", 0.9)).toBe("sure");
  });
});

const values: ExtractedData = {
  doc_type: "purchase_invoice",
  number: "SST/2026-27/0418",
  date: "2026-12-05",
  due_date: null,
  seller_name: "Sunrise Stationery Traders (SAMPLE)",
  seller_gstin: "27AAKFS9876Q1Z2",
  buyer_name: "Demo Ledger Pvt Ltd",
  buyer_gstin: "27AABCD1234E1Z5",
  place_of_supply: null,
  currency: "INR",
  against_invoice: null,
  payment_mode: null,
  payment_reference: null,
  taxable_value: 16200,
  cgst: 1083,
  sgst: 1083,
  igst: null,
  cess: null,
  round_off: null,
  total: 18366,
  tax_lines: [
    {
      type: "CGST",
      label: "CGST @ 6%",
      rate: 6,
      base: null,
      amount: 1083,
      included: false,
    },
    {
      type: "SGST",
      label: "SGST @ 6%",
      rate: 6,
      base: null,
      amount: 1083,
      included: false,
    },
  ],
  line_items: [
    {
      description: "A4 Copier Paper",
      hsn: "4802",
      qty: 10,
      rate: 1250,
      gst_rate: 12,
      amount: 12500,
    },
  ],
};

const extraction: Extraction = {
  data: values,
  machine_data: values,
  warnings: [
    "Seller GSTIN 27AAKFS9876Q1Z2 does not look valid. Please check it.",
  ],
  confidence: {},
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
  tax_ids: {
    seller: {
      value: "27AAKFS9876Q1Z2",
      type: "IN_GSTIN",
      name: "GSTIN (India)",
      country: "IN",
      format: true,
      checksum: false,
      official: "not_checked",
    },
    buyer: {
      value: "27AABCD1234E1Z5",
      type: "IN_GSTIN",
      name: "GSTIN (India)",
      country: "IN",
      format: true,
      checksum: true,
      official: "not_checked",
    },
  },
  tax_types: [
    { code: "CGST", name: "Central GST (India)" },
    { code: "SGST", name: "State GST (India)" },
    { code: "IGST", name: "Integrated GST (India)" },
    { code: "VAT", name: "VAT" },
  ],
  duplicate_of: null,
  edited: false,
  approved_at: null,
  document_type: "purchase_invoice",
  status: "needs_review",
  updated_at: "2026-12-08T06:00:00Z",
};

describe("Invoice values (review)", () => {
  beforeEach(() => {
    vi.mocked(documentsService.get).mockResolvedValue({
      ...doc,
      kind: "email_body",
      status: "needs_review",
      status_label: "Needs review",
    });
    vi.mocked(documentsService.text).mockResolvedValue([]);
    vi.mocked(documentsService.extraction).mockResolvedValue(extraction);
  });

  it("shows the values and warnings, and saves corrections with approval", async () => {
    vi.mocked(documentsService.saveExtraction).mockResolvedValue({
      ...extraction,
      status: "approved",
    });
    wrap(<DocumentDetail id="d1" />);
    const number = await screen.findByLabelText("Number");
    expect(number).toHaveValue("SST/2026-27/0418");
    expect(screen.getByLabelText("Total")).toHaveValue("18366");
    expect(screen.getByText(/does not look valid/)).toBeInTheDocument();
    expect(screen.getByLabelText("Line 1 Description")).toHaveValue(
      "A4 Copier Paper",
    );

    await userEvent.clear(number);
    await userEvent.type(number, "SST-0418");
    await userEvent.clear(screen.getByLabelText("Tax 1 Tax amount"));
    await userEvent.type(screen.getByLabelText("Tax 1 Tax amount"), "1,083.50");
    await userEvent.click(screen.getByRole("button", { name: "Approve" }));
    const [id, data, approve] = vi.mocked(documentsService.saveExtraction).mock
      .calls[0];
    expect(id).toBe("d1");
    expect(approve).toBe(true);
    expect(data.number).toBe("SST-0418");
    expect(data.tax_lines?.[0]).toEqual({
      type: "CGST",
      label: "CGST @ 6%",
      rate: 6,
      base: null,
      amount: 1083.5,
      included: false,
    });
    expect(data.line_items[0].amount).toBe(12500);
  });

  it("shows the tax ID checks and never claims an official check", async () => {
    wrap(<DocumentDetail id="d1" />);
    expect(await screen.findByLabelText("Seller tax ID")).toHaveValue(
      "27AAKFS9876Q1Z2",
    );
    const checks = screen.getAllByLabelText("Tax ID check");
    expect(checks[0]).toHaveTextContent(
      "GSTIN (India): format OK · check digit wrong · official register not checked",
    );
    expect(checks[1]).toHaveTextContent("check digit OK");
    await userEvent.type(screen.getByLabelText("Seller tax ID"), "X");
    expect(
      screen.getByText("Save to check this tax ID again."),
    ).toBeInTheDocument();
  });

  it("adds a tax line of another type and removes one", async () => {
    wrap(<DocumentDetail id="d1" />);
    await screen.findByLabelText("Tax 1 type");
    await userEvent.click(screen.getByRole("button", { name: "Add tax" }));
    await userEvent.selectOptions(screen.getByLabelText("Tax 3 type"), "IGST");
    await userEvent.type(screen.getByLabelText("Tax 3 Tax amount"), "10");
    await userEvent.click(screen.getByRole("button", { name: "Remove tax 1" }));
    await userEvent.click(
      screen.getByRole("button", { name: "Save without approving" }),
    );
    const [, data] = vi.mocked(documentsService.saveExtraction).mock.calls[0];
    expect(data.tax_lines?.map((t) => [t.type, t.amount])).toEqual([
      ["SGST", 1083],
      ["IGST", 10],
    ]);
  });

  it("warns about a possible duplicate with a link to the first file", async () => {
    vi.mocked(documentsService.extraction).mockResolvedValue({
      ...extraction,
      duplicate_of: { id: "d0", filename: "first.pdf", status: "approved" },
    });
    wrap(<DocumentDetail id="d1" />);
    const note = await screen.findByLabelText("Possible duplicate");
    expect(note).toHaveTextContent("Nothing was deleted");
    expect(screen.getByRole("link", { name: "first.pdf" })).toHaveAttribute(
      "href",
      "/documents/d0",
    );
  });

  it("shows the label and value as printed on the invoice under a field", async () => {
    vi.mocked(documentsService.extraction).mockResolvedValue({
      ...extraction,
      originals: {
        number: { label: "Rechnungsnummer", value: "RE-2026-0042" },
      },
    });
    wrap(<DocumentDetail id="d1" />);
    expect(await screen.findByLabelText("Number")).toBeInTheDocument();
    expect(screen.getByLabelText("Number on the invoice")).toHaveTextContent(
      "On the invoice: Rechnungsnummer: RE-2026-0042",
    );
  });

  it("shows the English translation under a German description, never in place of it", async () => {
    const german = {
      ...values,
      currency: "EUR",
      line_items: [
        { ...values.line_items[0], description: "Bremsbeläge (Satz)" },
        { ...values.line_items[0], description: "Fliesen 2 m²" },
      ],
    };
    vi.mocked(documentsService.extraction).mockResolvedValue({
      ...extraction,
      language: "de",
      data: german,
      machine_data: german,
      translation: {
        available: true,
        reason: "",
        engine: "Argos Translate German-English (offline)",
        texts: {
          "Bremsbeläge (Satz)": "Brake linings (set)",
          "Fliesen 2 m²": "Tiles 2 m2",
        },
        numbers_differ: ["Fliesen 2 m²"],
      },
    });
    wrap(<DocumentDetail id="d1" />);
    expect(await screen.findByLabelText("Line 1 Description")).toHaveValue(
      "Bremsbeläge (Satz)",
    );
    expect(screen.getByLabelText("Line 1 English")).toHaveTextContent(
      "English (machine translation): Brake linings (set)",
    );
    expect(screen.getByLabelText("Line 1 English")).not.toHaveTextContent(
      "numbers differ",
    );
    expect(screen.getByLabelText("Line 2 English")).toHaveTextContent(
      "The numbers differ from the original. The original is what counts.",
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Save without approving" }),
    );
    const [, data] = vi.mocked(documentsService.saveExtraction).mock.calls[0];
    expect(data.line_items[0].description).toBe("Bremsbeläge (Satz)");
  });

  it("says why there is no English translation", async () => {
    vi.mocked(documentsService.extraction).mockResolvedValue({
      ...extraction,
      language: "de",
      translation: {
        available: false,
        reason:
          "Translation is switched off (TRANSLATION_ENABLED=False in .env).",
        engine: "Argos Translate German-English (offline)",
        texts: {},
        numbers_differ: [],
      },
    });
    wrap(<DocumentDetail id="d1" />);
    expect(
      await screen.findByText(
        /No English translation. Translation is switched off/,
      ),
    ).toBeInTheDocument();
    expect(screen.queryByLabelText("Line 1 English")).not.toBeInTheDocument();
  });

  it("shows the GSTIN of documents read before L4 as the tax ID", async () => {
    const old = { ...values, tax_lines: undefined, seller_tax_id: undefined };
    vi.mocked(documentsService.extraction).mockResolvedValue({
      ...extraction,
      data: old,
      machine_data: old,
    });
    wrap(<DocumentDetail id="d1" />);
    expect(await screen.findByLabelText("Seller tax ID")).toHaveValue(
      "27AAKFS9876Q1Z2",
    );
  });

  it("refuses words in amount boxes", async () => {
    wrap(<DocumentDetail id="d1" />);
    const total = await screen.findByLabelText("Total");
    await userEvent.clear(total);
    await userEvent.type(total, "lots");
    await userEvent.click(
      screen.getByRole("button", { name: "Save without approving" }),
    );
    expect(
      screen.getByText(/Please write a number in: Total/),
    ).toBeInTheDocument();
    expect(documentsService.saveExtraction).not.toHaveBeenCalled();
  });

  it("adds and removes line items", async () => {
    wrap(<DocumentDetail id="d1" />);
    await screen.findByLabelText("Line 1 Description");
    await userEvent.click(screen.getByRole("button", { name: "Add line" }));
    expect(screen.getByLabelText("Line 2 Description")).toHaveValue("");
    await userEvent.click(
      screen.getByRole("button", { name: "Remove line 1" }),
    );
    expect(
      screen.queryByLabelText("Line 2 Description"),
    ).not.toBeInTheDocument();
  });

  it("reads Indian number formats", () => {
    expect(toNumber("1,08,366.50")).toBe(108366.5);
    expect(toNumber("₹ 463.5")).toBe(463.5);
    expect(toNumber("")).toBeNull();
    expect(toNumber("12abc")).toBeNaN();
  });
});

describe("Download extracted data", () => {
  it("shows values found and downloads Excel or CSV", async () => {
    vi.mocked(documentsService.list).mockResolvedValue({
      count: 1,
      next: null,
      previous: null,
      results: [
        {
          ...doc,
          status: "needs_review",
          status_label: "Needs review",
          document_type: "purchase_invoice",
          summary: {
            number: "SST-0418",
            date: "2026-12-05",
            party: "Sunrise",
            total: 18366,
            currency: "INR",
            duplicate: false,
            warnings: 1,
          },
        },
      ],
    });
    vi.mocked(documentsService.exportFile).mockResolvedValue();
    wrap(<DocumentsView />);
    expect(
      await screen.findByText("Purchase invoice SST-0418"),
    ).toBeInTheDocument();
    expect(screen.getByText("₹18,366.00")).toBeInTheDocument();
    expect(screen.getByText("1 warning to check")).toBeInTheDocument();

    await userEvent.click(
      screen.getByRole("button", { name: "Download data" }),
    );
    expect(vi.mocked(documentsService.exportFile).mock.calls[0][0]).toEqual({
      file: "xlsx",
      only_approved: false,
      document_type: undefined,
    });
    await userEvent.selectOptions(screen.getByLabelText("Format"), "csv_items");
    await userEvent.click(screen.getByLabelText("Only approved"));
    await userEvent.click(
      screen.getByRole("button", { name: "Download data" }),
    );
    expect(vi.mocked(documentsService.exportFile).mock.calls[1][0]).toEqual({
      file: "csv",
      table: "items",
      only_approved: true,
      document_type: undefined,
    });
    await userEvent.selectOptions(screen.getByLabelText("Format"), "csv_taxes");
    await userEvent.click(
      screen.getByRole("button", { name: "Download data" }),
    );
    expect(
      vi.mocked(documentsService.exportFile).mock.calls[2][0],
    ).toMatchObject({
      file: "csv",
      table: "taxes",
    });
  });
});
