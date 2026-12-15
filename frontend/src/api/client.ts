import type {
  GeneratedDocument,
  HealthInfo,
  Job,
  ParsedSpreadsheet,
  PreviewPageImage,
  SettingsData,
  Template,
  TermsPreset,
  WorkOrderDocument,
  WorkOrderHealth,
  WorkOrderItem,
  WorkOrderJob,
  WorkOrderParsedSpreadsheet,
  WorkOrderPayload,
  WorkOrderTerm,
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

  workOrders: {
    health: () => request<WorkOrderHealth>("/work-orders/health"),
    templatePreview: () => request<{ pages: PreviewPageImage[] }>("/work-orders/template/preview"),
    calculate: (items: WorkOrderItem[]) =>
      request<{ total_amount: number; total_formatted: string; amount_in_words: string }>(
        "/work-orders/calculate",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(items),
        }
      ),
    preview: (payload: WorkOrderPayload) =>
      request<{
        total_amount: number;
        total_formatted: string;
        amount_in_words: string;
        validation: { valid: boolean; page_count: number; file_size: number };
        pages: PreviewPageImage[];
        reference_pages: PreviewPageImage[];
      }>("/work-orders/preview", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }),
    parseBulk: async (file: File) => {
      const fd = new FormData();
      fd.append("file", file);
      return request<WorkOrderParsedSpreadsheet>("/work-orders/parse-bulk", {
        method: "POST",
        body: fd,
      });
    },
    generate: (records: WorkOrderPayload[], mode = "single") =>
      request<WorkOrderJob>("/work-orders/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ records, mode }),
      }),
    listJobs: () => request<WorkOrderJob[]>("/work-orders/jobs"),
    getJob: (jobId: string) =>
      request<{ job: WorkOrderJob; documents: WorkOrderDocument[] }>(
        `/work-orders/jobs/${encodeURIComponent(jobId)}`
      ),
    retryJob: (jobId: string) =>
      request<{ retried_count: number; status: string }>(
        `/work-orders/jobs/${encodeURIComponent(jobId)}/retry-failed`,
        { method: "POST" }
      ),
    deleteJob: (jobId: string) =>
      request<{ status: string }>(`/work-orders/jobs/${encodeURIComponent(jobId)}`, {
        method: "DELETE",
      }),
    listDocuments: (search = "", jobId = "") => {
      const p = new URLSearchParams();
      if (search) p.set("search", search);
      if (jobId) p.set("job_id", jobId);
      const qs = p.toString();
      return request<WorkOrderDocument[]>(`/work-orders/documents${qs ? `?${qs}` : ""}`);
    },
    previewDocument: (docId: string) =>
      request<{ document: WorkOrderDocument; pages: PreviewPageImage[] }>(
        `/work-orders/documents/${encodeURIComponent(docId)}/preview`
      ),
    deleteDocument: (docId: string) =>
      request<{ status: string }>(`/work-orders/documents/${encodeURIComponent(docId)}`, {
        method: "DELETE",
      }),
    downloadUrl: (docId: string) =>
      `${BASE}/work-orders/documents/${encodeURIComponent(docId)}/download`,
    zipUrl: (jobId: string) =>
      `${BASE}/work-orders/jobs/${encodeURIComponent(jobId)}/download-zip`,
    listPresets: () => request<TermsPreset[]>("/work-orders/terms-presets"),
    savePreset: (name: string, terms_conditions: WorkOrderTerm[]) =>
      request<TermsPreset>("/work-orders/terms-presets", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name, terms_conditions }),
      }),
    deletePreset: (presetId: string) =>
      request<{ status: string }>(`/work-orders/terms-presets/${encodeURIComponent(presetId)}`, {
        method: "DELETE",
      }),
  },
};
