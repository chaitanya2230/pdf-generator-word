export type NavPage =
  | "dashboard"
  | "create"
  | "templates"
  | "bulk"
  | "documents"
  | "history"
  | "wo-create"
  | "wo-bulk"
  | "wo-history"
  | "settings";

export interface Template {
  id: string;
  name: string;
  description: string;
  kind: "docx" | "pdf";
  is_harvik_master: boolean;
  placeholders: string[];
  page_count: number;
  file_size: number;
  created_at: string;
  preview_available: boolean;
}

export interface Job {
  id: string;
  template_id: string;
  template_name: string;
  mode: string;
  status: "queued" | "running" | "completed" | "partial" | "failed";
  total_count: number;
  success_count: number;
  failed_count: number;
  has_zip_pdf: boolean;
  has_zip_docx: boolean;
  error_message?: string | null;
  created_at: string;
  completed_at?: string | null;
}

export interface GeneratedDocument {
  id: string;
  job_id: string;
  template_id: string;
  candidate_name: string;
  offer_reference: string;
  filename_base: string;
  status: "pending" | "completed" | "failed";
  error_message?: string | null;
  page_count: number;
  has_pdf: boolean;
  has_docx: boolean;
  payload: Record<string, string>;
  created_at: string;
}

export interface PreviewPageImage {
  page: number;
  width: number;
  height: number;
  data_url: string;
}

export interface EngineStatus {
  libreoffice: boolean;
  word_com: boolean;
  serverless_fallback?: boolean;
  pymupdf?: boolean;
  carlito_fonts?: boolean;
}

export interface HealthInfo {
  status: string;
  ready?: boolean;
  active_engine?: string;
  pymupdf_version?: string;
  engines: EngineStatus;
  brand_assets_ok: boolean;
  brand_assets: Record<string, { filename: string; exists: boolean; size: number }>;
  work_order_assets_ok?: boolean;
  carlito_fonts_ok?: boolean;
  templates_ok?: boolean;
  missing_files?: string[];
  harvik_defaults: Record<string, string>;
  placeholder_labels: Record<string, string>;
  supabase?: { configured: boolean; tables_ready: boolean; storage_mode: string };
}

export interface ParsedSpreadsheet {
  filename: string;
  row_count: number;
  columns: string[];
  suggested_mapping: Record<string, string>;
  rows: Record<string, string>[];
  mapped_records: Record<string, string>[];
  missing_issues: { row: number; missing_fields: string[] }[];
  duplicate_rows: number[];
}

export interface SettingsData {
  converter_mode: string;
  max_bulk_records: number;
  worker_concurrency: number;
  ai_provider: string;
  ai_model: string;
  ai_api_key: string;
  ai_api_key_configured?: boolean;
  engines: EngineStatus;
}

export interface AttnContact {
  name: string;
  designation: string;
  department: string;
  institution_campus: string;
  role: string;
}

export interface WorkOrderItem {
  sno: string;
  description: string;
  amount: string;
}

export interface WorkOrderTerm {
  kind: "numbered" | "paragraph";
  label: string;
  text: string;
}

export interface TermsPreset {
  id: string;
  name: string;
  terms_conditions: WorkOrderTerm[];
  is_default: boolean;
  created_at: string;
}

export interface WorkOrderPayload {
  date: string;
  place: string;
  reference_number: string;
  organization_name: string;
  recipient_address: string;
  attn_contacts: AttnContact[];
  subject: string;
  greeting: string;
  intro_paragraph: string;
  project_title: string;
  project_description: string;
  items: WorkOrderItem[];
  terms_conditions: WorkOrderTerm[];
}

export interface WorkOrderHealth {
  status: string;
  ready?: boolean;
  master_pdf_path?: string;
  master_pdf_exists: boolean;
  master_pdf_size?: number;
  assets_ok: boolean;
  pymupdf_ok?: boolean;
  carlito_fonts_ok?: boolean;
  assets: Record<string, { filename: string; exists: boolean; size: number }>;
  defaults: WorkOrderPayload;
  default_terms: WorkOrderTerm[];
}

export interface WorkOrderJob {
  id: string;
  mode: string;
  status: "queued" | "running" | "completed" | "partial" | "failed";
  total_count: number;
  success_count: number;
  failed_count: number;
  has_zip_pdf: boolean;
  error_message?: string | null;
  created_at: string;
  completed_at?: string | null;
}

export interface WorkOrderDocument {
  id: string;
  job_id: string;
  reference_number: string;
  organization_name: string;
  filename_base: string;
  total_amount: number;
  total_formatted: string;
  amount_in_words: string;
  status: "pending" | "completed" | "failed";
  error_message?: string | null;
  page_count: number;
  has_pdf: boolean;
  payload: WorkOrderPayload;
  created_at: string;
}

export interface WorkOrderParsedSpreadsheet {
  filename: string;
  raw_row_count: number;
  work_order_count: number;
  columns: string[];
  work_orders: (WorkOrderPayload & {
    total_amount: number;
    total_formatted: string;
    amount_in_words: string;
  })[];
  missing_issues: { row: number; missing_fields: string[] }[];
}
