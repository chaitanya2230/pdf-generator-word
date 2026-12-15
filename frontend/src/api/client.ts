import type {
  GeneratedDocument,
  HealthInfo,
  Job,
  ParsedSpreadsheet,
  PreviewPageImage,
  SettingsData,
  Template,
} from "../types";

const BASE = "/api";

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${url}`, init);
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (data?.detail) msg = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
    } catch {
      // ignore
    }
    throw new Error(msg);
  }
  return res.json();
}

export const api = {
  health: () => request<HealthInfo>("/health"),

  dashboard: () =>
    request<{
      stats: { total_pdfs: number; total_templates: number; total_jobs: number; failed_docs: number };
      recent_jobs: Job[];
      recent_documents: GeneratedDocument[];
      engines: { libreoffice: boolean; word_com: boolean };
    }>("/dashboard"),

  listTemplates: () => request<Template[]>("/templates"),

  uploadTemplate: async (file: File, name: string, description: string) => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("name", name);
    fd.append("description", description);
    return request<Template>("/templates/upload", { method: "POST", body: fd });
  },

  inspectTemplate: (id: string) =>
    request<{
      template: Template;
      details: Record<string, unknown>;
      preview_pages: PreviewPageImage[];
      default_values: Record<string, string>;
      placeholder_labels: Record<string, string>;
    }>(`/templates/${encodeURIComponent(id)}/inspect`),

  deleteTemplate: (id: string) =>
    request<{ status: string }>(`/templates/${encodeURIComponent(id)}`, { method: "DELETE" }),

  parseSpreadsheet: async (file: File, templateId: string) => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("template_id", templateId);
    return request<ParsedSpreadsheet>("/data/parse", { method: "POST", body: fd });
  },

  suggestMapping: (columns: string[], placeholders: string[], sampleRows: Record<string, string>[]) =>
    request<{
      source: string;
      mapping: Record<string, string>;
      missing_placeholders: string[];
      note: string;
    }>("/ai/suggest-mapping", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ columns, placeholders, sample_rows: sampleRows }),
    }),

  previewSample: (templateId: string, record: Record<string, string>) =>
    request<{
      replacements: number;
      validation: { valid: boolean; page_count: number; file_size: number; unreplaced_placeholders: string[] };
      pages: PreviewPageImage[];
      reference_pages: PreviewPageImage[];
    }>("/preview/sample", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ template_id: templateId, record }),
    }),

  generate: (payload: {
    template_id: string;
    records: Record<string, string>[];
    mode: string;
    filename_prefix?: string;
  }) =>
    request<Job>("/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  listJobs: () => request<Job[]>("/jobs"),

  getJob: (jobId: string) =>
    request<{ job: Job; documents: GeneratedDocument[] }>(`/jobs/${encodeURIComponent(jobId)}`),

  retryFailedJob: (jobId: string) =>
    request<{ retried_count: number; status: string }>(`/jobs/${encodeURIComponent(jobId)}/retry-failed`, {
      method: "POST",
    }),

  deleteJob: (jobId: string) =>
    request<{ status: string }>(`/jobs/${encodeURIComponent(jobId)}`, { method: "DELETE" }),

  listDocuments: (search = "", jobId = "") => {
    const params = new URLSearchParams();
    if (search) params.set("search", search);
    if (jobId) params.set("job_id", jobId);
    const qs = params.toString();
    return request<GeneratedDocument[]>(`/documents${qs ? `?${qs}` : ""}`);
  },

  previewDocument: (docId: string) =>
    request<{ document: GeneratedDocument; pages: PreviewPageImage[] }>(
      `/documents/${encodeURIComponent(docId)}/preview`
    ),

  deleteDocument: (docId: string) =>
    request<{ status: string }>(`/documents/${encodeURIComponent(docId)}`, { method: "DELETE" }),

  getSettings: () => request<SettingsData>("/settings"),

  updateSettings: (updates: Partial<SettingsData>) =>
    request<SettingsData>("/settings", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(updates),
    }),

  docDownloadUrl: (docId: string, kind: "pdf" | "docx") =>
    `${BASE}/documents/${encodeURIComponent(docId)}/download/${kind}`,

  jobZipUrl: (jobId: string, kind: "pdf" | "docx") =>
    `${BASE}/jobs/${encodeURIComponent(jobId)}/download-zip/${kind}`,
};
