export type NavPage =
  | "dashboard"
  | "create"
  | "templates"
  | "bulk"
  | "documents"
  | "history"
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

export interface HealthInfo {
  status: string;
  engines: { libreoffice: boolean; word_com: boolean };
  brand_assets_ok: boolean;
  brand_assets: Record<string, { filename: string; exists: boolean; size: number }>;
  harvik_defaults: Record<string, string>;
  placeholder_labels: Record<string, string>;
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
  engines: { libreoffice: boolean; word_com: boolean };
}
