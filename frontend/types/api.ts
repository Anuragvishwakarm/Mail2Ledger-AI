// Types mirroring the backend API contract (see documentation/API_DOCUMENTATION.md).

export interface User {
  id: number;
  full_name: string;
  email: string;
  created_at: string;
}

export interface ApiErrorBody {
  error: {
    code: string;
    message: string;
    details: Record<string, string[] | string | number>;
  };
}

export interface RegisterInput {
  full_name: string;
  email: string;
  password: string;
  password_confirm: string;
}

export interface LoginInput {
  email: string;
  password: string;
}

export type ConnectionStatus =
  | "connected"
  | "authorization_required"
  | "token_expired"
  | "access_revoked"
  | "connection_failed"
  | "disconnected";

export interface EmailConnection {
  id: string;
  provider: "gmail";
  provider_label: string;
  email_address: string;
  status: ConnectionStatus;
  status_label: string;
  granted_scopes: string[];
  missing_scopes: string[];
  needs_reconnect: boolean;
  connected_at: string;
  last_successful_sync: string | null;
  last_error: string;
}

export interface Paginated<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export interface ConnectionEvent {
  id: number;
  event_type: string;
  event_label: string;
  email_address: string;
  connection: string | null;
  created_at: string;
}

export interface ConnectionSummary {
  total: number;
  active: number;
  failed: number;
  recent_events: ConnectionEvent[];
}

export interface MessageSummary {
  message_id: string;
  thread_id: string;
  sender: string;
  to: string;
  subject: string;
  received_at: string | null;
  snippet: string;
  is_unread: boolean;
  has_attachments: boolean;
}

export interface MessagePage {
  results: MessageSummary[];
  next_page_token: string | null;
  result_size_estimate: number;
}

// --- Documents (D1) ---

export type DocumentStatus =
  | "waiting"
  | "reading"
  | "text_ready"
  | "needs_review"
  | "approved"
  | "failed";
export type TextMethod = "" | "pdf_text" | "email_text" | "ocr_needed" | "ocr";
export type FileKind = "pdf" | "image" | "email_body";

export interface DocumentItem {
  id: string;
  status: DocumentStatus;
  status_label: string;
  document_type: string;
  document_type_label: string;
  page_count: number | null;
  text_method: TextMethod;
  text_method_label: string;
  note: string;
  can_retry: boolean;
  summary: DocumentSummary | null;
  error_message: string;
  kind: FileKind;
  filename: string;
  mime_type: string;
  size_bytes: number;
  email_from: string;
  email_subject: string;
  email_received_at: string | null;
  account_email: string;
  created_at: string;
  updated_at: string;
}

export interface AttachmentPreview {
  part_id: string;
  filename: string;
  mime_type: string;
  size: number;
  supported: boolean;
  reason: string;
  imported: boolean;
}

export interface MessagePreview {
  message_id: string;
  sender: string;
  subject: string;
  received_at: string | null;
  attachments: AttachmentPreview[];
  body: { available: boolean; mime_type: string; imported: boolean };
}

export interface ImportInput {
  connection_id: string;
  message_id: string;
  part_ids: string[];
  include_body: boolean;
}

export interface ImportItem {
  part_id: string;
  filename: string;
  result: "imported" | "duplicate" | "skipped";
  reason: string;
  document_id: string | null;
}

export interface ImportResult {
  imported: number;
  duplicates: number;
  skipped: number;
  items: ImportItem[];
}

export interface PageWord {
  /** text */
  t: string;
  /** box [x0, y0, x1, y1] as fractions (0 to 1) of the page width and height */
  b: [number, number, number, number];
  /** confidence 0 to 1 */
  c: number;
}

export type Box = [number, number, number, number];

export interface LayoutField {
  key: string;
  value: string;
  label: string;
  row: number;
  key_box: Box | null;
  value_box: Box | null;
}

export interface LayoutTable {
  box: Box | null;
  header: string[];
  header_labels: string[];
  rows: string[][];
}

export interface PageLayout {
  version?: number;
  lines?: {
    text: string;
    box: Box | null;
    words: number[];
    segments: string[];
  }[];
  blocks?: { kind: "text" | "table"; box: Box; text: string }[];
  fields?: LayoutField[];
  tables?: LayoutTable[];
  ignored?: number[];
}

export interface PageText {
  page_number: number;
  method: TextMethod;
  method_label: string;
  width: number;
  height: number;
  /** average word confidence 0 to 1, null when there are no words */
  mean_confidence: number | null;
  text: string;
  words: PageWord[];
  layout: PageLayout;
}

export interface DocumentSummary {
  number: string | null;
  date: string | null;
  party: string | null;
  total: number | null;
  currency: string | null;
  warnings: number;
  /** L4: same seller, number and total as an older document */
  duplicate: boolean;
}

export type DocType =
  | "purchase_invoice"
  | "sales_invoice"
  | "invoice"
  | "payment_receipt"
  | "other";

export interface LineItem {
  description: string | null;
  hsn: string | null;
  qty: number | null;
  rate: number | null;
  gst_rate: number | null;
  amount: number | null;
}

/** L4: one tax line (VAT 19 %, GST 5 %, CGST 9 %, ...) */
export interface TaxLine {
  /** code from the tax file: VAT, GST, HST, PST, QST, CGST, SGST, UTGST, IGST, CESS, OTHER */
  type: string;
  /** as printed on the invoice */
  label: string | null;
  rate: number | null;
  /** the amount the tax is on */
  base: number | null;
  amount: number | null;
  /** already inside the total ("inkl. MwSt.") */
  included: boolean;
}

/** L4: a tax ID checked offline. official is never checked (no outside service is contacted). */
export interface TaxIdStatus {
  value: string;
  type: string | null;
  name: string;
  country: string | null;
  format: boolean;
  checksum: boolean | null;
  official: "not_checked";
}

export interface ExtractedData {
  doc_type: DocType | null;
  number: string | null;
  date: string | null;
  due_date: string | null;
  seller_name: string | null;
  seller_gstin: string | null;
  seller_tax_id?: string | null;
  buyer_name: string | null;
  buyer_gstin: string | null;
  buyer_tax_id?: string | null;
  place_of_supply: string | null;
  currency: string | null;
  against_invoice: string | null;
  payment_mode: string | null;
  payment_reference: string | null;
  taxable_value: number | null;
  cgst: number | null;
  sgst: number | null;
  igst: number | null;
  cess: number | null;
  round_off: number | null;
  total: number | null;
  tax_lines?: TaxLine[];
  line_items: LineItem[];
}

export interface Extraction {
  data: ExtractedData;
  machine_data: ExtractedData;
  warnings: string[];
  confidence: Record<string, number>;
  /** values that can be read more than one way: field (or "country", "currency") -> reason */
  uncertain: Record<string, string>;
  /** as printed on the invoice: field -> original label and value */
  originals: Record<string, { label: string; value: string }>;
  /** language hint (en, de, ...), "" if unknown; never used for the country */
  language: string;
  /** country code from evidence on the invoice, "" = not sure */
  country: string;
  country_confidence: number | null;
  country_reasons: string[];
  country_by_user: boolean;
  country_choices: { code: string; name: string }[];
  tax_ids?: { seller?: TaxIdStatus; buyer?: TaxIdStatus };
  tax_types?: { code: string; name: string }[];
  duplicate_of?: {
    id: string;
    filename: string;
    status: DocumentStatus;
  } | null;
  /** L5 (optional): English text for German item descriptions; null for other languages */
  translation?: {
    available: boolean;
    reason: string;
    engine: string;
    texts: Record<string, string>;
    numbers_differ: string[];
  } | null;
  edited: boolean;
  approved_at: string | null;
  document_type: string;
  status: DocumentStatus;
  updated_at: string;
}

export interface ExportOptions {
  file: "xlsx" | "csv";
  table?: "documents" | "items" | "taxes";
  only_approved?: boolean;
  document_type?: string;
}

export interface AutoImportSetting {
  enabled: boolean;
  days_back: number;
  last_run_at: string | null;
  last_result: Partial<AutoImportResult>;
}

export interface AutoImportResult {
  checked: number;
  imported: number;
  duplicates: number;
  skipped: number;
  error: string;
}

export interface DashboardData {
  month: string;
  totals: {
    purchases: number;
    sales: number;
    gst_paid: number;
    gst_collected: number;
    net_gst: number;
    receipts: number;
    unknown_invoices: number;
  };
  counts: Record<
    "purchase_invoice" | "sales_invoice" | "invoice" | "payment_receipt",
    number
  >;
  status_counts: {
    needs_review: number;
    approved: number;
    failed: number;
    in_progress: number;
  };
  top_vendors: { name: string; total: number }[];
  top_customers: { name: string; total: number }[];
  months: { month: string; purchases: number; sales: number }[];
}
