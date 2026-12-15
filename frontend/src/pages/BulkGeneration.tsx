import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  Eye,
  FileArchive,
  FileSpreadsheet,
  Loader2,
  Sparkles,
  UploadCloud,
  Wand2,
} from "lucide-react";
import { api } from "../api/client";
import { PagePreviewModal } from "../components/PagePreviewModal";
import { StatusBadge } from "../components/StatusBadge";
import type { HealthInfo, Job, ParsedSpreadsheet, PreviewPageImage, Template } from "../types";

interface Props {
  health: HealthInfo | null;
}

export const BulkGeneration: React.FC<Props> = ({ health }) => {
  const [templates, setTemplates] = useState<Template[]>([]);
  const [templateId, setTemplateId] = useState("");
  const [parsed, setParsed] = useState<ParsedSpreadsheet | null>(null);
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [parsing, setParsing] = useState(false);
  const [aiLoading, setAiLoading] = useState(false);
  const [aiNote, setAiNote] = useState<string | null>(null);

  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewModal, setPreviewModal] = useState<{
    pages: PreviewPageImage[];
    referencePages: PreviewPageImage[];
    title: string;
    subtitle: string;
  } | null>(null);

  const [generating, setGenerating] = useState(false);
  const [activeJob, setActiveJob] = useState<Job | null>(null);
  const [error, setError] = useState<string | null>(null);

  const selectedTemplate = templates.find((t) => t.id === templateId) || null;

  useEffect(() => {
    api.listTemplates().then((list) => {
      setTemplates(list);
      if (list.length > 0) setTemplateId(list[0].id);
    });
  }, []);

  const buildMappedRecords = (): Record<string, string>[] => {
    if (!parsed || !selectedTemplate) return [];
    const defaults = selectedTemplate.is_harvik_master ? health?.harvik_defaults || {} : {};
    return parsed.rows.map((row) => {
      const rec: Record<string, string> = {};
      for (const ph of selectedTemplate.placeholders) {
        const col = mapping[ph];
        const v = col ? String(row[col] ?? "").trim() : "";
        rec[ph] = v || defaults[ph] || "";
      }
      return rec;
    });
  };

  const handleFileUpload = async (file: File) => {
    if (!templateId) return;
    setError(null);
    setAiNote(null);
    setActiveJob(null);
    setParsing(true);
    try {
      const res = await api.parseSpreadsheet(file, templateId);
      setParsed(res);
      setMapping(res.suggested_mapping);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to parse spreadsheet.");
    } finally {
      setParsing(false);
    }
  };

  const downloadSampleCsv = () => {
    const csv = [
      "Name,Address,Offer Reference,Offer Date,Place,Role,Start Date,End Date,Work Location,Working Hours,Stipend",
      '"Aarav Sharma","Madhapur, Hyderabad, Telangana - 500081","HT/INT/GAI/2026/201","28 September 2026","Hyderabad","Generative AI and LLM Engineering Intern","01 October 2026","31 March 2027","Hybrid – remote-first; office presence as and when required","10:00 AM to 5:00 PM, Monday to Friday.","₹5,000 per month, payable after successful completion of the one-month training period."',
      '"Priya Nair","MVP Colony, Visakhapatnam, Andhra Pradesh - 530017","HT/INT/GAI/2026/202","28 September 2026","Hyderabad","Python Backend Intern","01 October 2026","31 March 2027","Hybrid – remote-first; office presence as and when required","10:00 AM to 5:00 PM, Monday to Friday.","₹5,000 per month, payable after successful completion of the one-month training period."',
      '"Karthik Reddy","T. Nagar, Chennai, Tamil Nadu - 600017","HT/INT/GAI/2026/203","28 September 2026","Hyderabad","Machine Learning Intern","01 October 2026","31 March 2027","Hybrid – remote-first; office presence as and when required","10:00 AM to 5:00 PM, Monday to Friday.","₹6,000 per month, payable after successful completion of the one-month training period."',
    ].join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "harvik_sample_candidates.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleAiSuggest = async () => {
    if (!parsed || !selectedTemplate) return;
    setAiLoading(true);
    setAiNote(null);
    try {
      const res = await api.suggestMapping(
        parsed.columns,
        selectedTemplate.placeholders,
        parsed.rows.slice(0, 3)
      );
      setMapping(res.mapping);
      setAiNote(res.note);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Mapping suggestion failed.");
    } finally {
      setAiLoading(false);
    }
  };

  const handlePreviewFirst = async () => {
    if (!selectedTemplate || !parsed) return;
    const recs = buildMappedRecords();
    if (recs.length === 0) return;
    setPreviewLoading(true);
    setError(null);
    try {
      const res = await api.previewSample(selectedTemplate.id, recs[0]);
      setPreviewModal({
        pages: res.pages,
        referencePages: res.reference_pages,
        title: `Sample Verification — ${recs[0].candidate_name || "Row 1"}`,
        subtitle: `Row 1 of ${recs.length} • ${res.validation.page_count} pages • Compare against original reference before bulk generation`,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Preview generation failed.");
    } finally {
      setPreviewLoading(false);
    }
  };

  const handleStartBulk = async () => {
    if (!selectedTemplate || !parsed) return;
    const recs = buildMappedRecords();
    if (recs.length === 0) return;
    setError(null);
    setGenerating(true);
    try {
      const job = await api.generate({
        template_id: selectedTemplate.id,
        records: recs,
        mode: "bulk_csv",
        filename_prefix: selectedTemplate.is_harvik_master ? "Internship_Offer" : "Document",
      });
      setActiveJob(job);

      const poll = async () => {
        const detail = await api.getJob(job.id);
        setActiveJob(detail.job);
        if (detail.job.status === "running" || detail.job.status === "queued") {
          setTimeout(poll, 900);
        } else {
          setGenerating(false);
        }
      };
      await poll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Bulk generation failed.");
      setGenerating(false);
    }
  };

  const mappedRecords = buildMappedRecords();
  const progressPct =
    activeJob && activeJob.total_count > 0
      ? Math.round(((activeJob.success_count + activeJob.failed_count) / activeJob.total_count) * 100)
      : 0;

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Bulk Generation</h1>
          <p className="mt-1 text-sm text-slate-500">
            Option B — Upload Excel/CSV, verify column mappings & sample PDF, then generate 10–500+
            PDFs with ZIP export.
          </p>
        </div>

        <button
          onClick={downloadSampleCsv}
          className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 shadow-sm hover:bg-slate-50"
        >
          <FileSpreadsheet className="h-4 w-4 text-emerald-600" />
          Download Sample CSV
        </button>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          {error}
        </div>
      )}

      {/* Step 1: Template & Upload */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="rounded-xl border border-slate-200/80 bg-white p-5 shadow-sm lg:col-span-4">
          <label className="block text-xs font-semibold uppercase tracking-wider text-slate-500">
            1. Target Template
          </label>
          <select
            value={templateId}
            onChange={(e) => {
              setTemplateId(e.target.value);
              setParsed(null);
            }}
            className="mt-2 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900"
          >
            {templates.map((t) => (
              <option key={t.id} value={t.id}>
                {t.name}
              </option>
            ))}
          </select>
          {selectedTemplate && (
            <p className="mt-2.5 text-xs text-slate-500">
              {selectedTemplate.placeholders.length} placeholders expected. Missing spreadsheet
              columns automatically fall back to template defaults where configured.
            </p>
          )}
        </div>

        <div className="rounded-xl border border-slate-200/80 bg-white p-5 shadow-sm lg:col-span-8">
          <label className="block text-xs font-semibold uppercase tracking-wider text-slate-500">
            2. Upload Excel (.xlsx / .xls) or CSV File
          </label>
          <label className="mt-2 flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-slate-200 bg-slate-50/70 px-6 py-7 transition hover:border-brand-400 hover:bg-brand-50/30">
            <UploadCloud className="h-8 w-8 text-brand-600" />
            <span className="mt-2 text-sm font-medium text-slate-700">
              {parsing
                ? "Parsing spreadsheet..."
                : parsed
                ? `Loaded ${parsed.filename} (${parsed.row_count} rows, ${parsed.columns.length} columns)`
                : "Click to choose an Excel (.xlsx) or CSV file"}
            </span>
            <span className="mt-1 text-xs text-slate-500">One row generates one personalized PDF</span>
            <input
              type="file"
              accept=".csv,.xlsx,.xls"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) handleFileUpload(f);
              }}
            />
          </label>
        </div>
      </div>

      {/* Step 2: Column Mapping & Validation */}
      {parsed && selectedTemplate && (
        <>
          <div className="rounded-xl border border-slate-200/80 bg-white p-6 shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
              <div>
                <h2 className="text-base font-semibold text-slate-900">
                  3. Column Mapping & Validation
                </h2>
                <p className="text-xs text-slate-500">
                  Detected {parsed.columns.length} columns across {parsed.row_count} candidate
                  records.
                </p>
              </div>
              <div className="flex items-center gap-2">
                {parsed.duplicate_rows.length > 0 && (
                  <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-3 py-1 text-xs font-medium text-amber-800">
                    <AlertTriangle className="h-3.5 w-3.5" />
                    {parsed.duplicate_rows.length} duplicate rows detected (rows{" "}
                    {parsed.duplicate_rows.slice(0, 5).join(", ")})
                  </span>
                )}
                <button
                  onClick={handleAiSuggest}
                  disabled={aiLoading}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  <Wand2 className="h-3.5 w-3.5 text-brand-600" />
                  {aiLoading ? "Analyzing..." : "Auto-Map Columns"}
                </button>
              </div>
            </div>

            {aiNote && (
              <div className="mt-3 rounded-lg bg-brand-50 px-3 py-2 text-xs text-brand-800">
                {aiNote}
              </div>
            )}

            <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {selectedTemplate.placeholders.map((ph) => (
                <div key={ph} className="rounded-lg border border-slate-200 p-3">
                  <div className="flex items-center justify-between text-xs font-medium text-slate-700">
                    <span>{health?.placeholder_labels?.[ph] || ph}</span>
                    <code className="text-[11px] text-slate-400">{`{{${ph}}}`}</code>
                  </div>
                  <select
                    value={mapping[ph] || ""}
                    onChange={(e) => setMapping((m) => ({ ...m, [ph]: e.target.value }))}
                    className="mt-2 w-full rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs text-slate-800"
                  >
                    <option value="">
                      {selectedTemplate.is_harvik_master ? "(Use HARVIK Default)" : "— Unmapped —"}
                    </option>
                    {parsed.columns.map((col) => (
                      <option key={col} value={col}>
                        {col}
                      </option>
                    ))}
                  </select>
                </div>
              ))}
            </div>
          </div>

          {/* Step 3: Candidate Preview Table & Action Bar */}
          <div className="rounded-xl border border-slate-200/80 bg-white shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-6 py-4">
              <div>
                <h2 className="text-base font-semibold text-slate-900">
                  4. Candidate Records Preview ({mappedRecords.length})
                </h2>
                <p className="text-xs text-slate-500">
                  Verify the first sample document side-by-side before generating all{" "}
                  {mappedRecords.length} PDFs.
                </p>
              </div>

              <div className="flex items-center gap-2.5">
                <button
                  onClick={handlePreviewFirst}
                  disabled={previewLoading}
                  className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
                >
                  {previewLoading ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <Eye className="h-4 w-4 text-slate-500" />
                  )}
                  Verify Sample PDF
                </button>
                <button
                  onClick={handleStartBulk}
                  disabled={generating || mappedRecords.length === 0}
                  className="inline-flex items-center gap-2 rounded-lg bg-brand-700 px-4 py-2 text-sm font-medium text-white shadow-sm hover:bg-brand-600 disabled:opacity-50"
                >
                  {generating ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <Sparkles className="h-4 w-4" />
                  )}
                  Generate {mappedRecords.length} PDFs
                </button>
              </div>
            </div>

            {activeJob && (
              <div className="border-b border-slate-100 bg-slate-50/70 px-6 py-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center gap-3">
                    {activeJob.status === "completed" ? (
                      <CheckCircle2 className="h-5 w-5 text-emerald-600" />
                    ) : (
                      <Loader2 className="h-5 w-5 animate-spin text-brand-600" />
                    )}
                    <div>
                      <div className="text-sm font-semibold text-slate-900">
                        Bulk Job Progress: {activeJob.success_count} succeeded,{" "}
                        {activeJob.failed_count} failed of {activeJob.total_count}
                      </div>
                      <div className="text-xs text-slate-500">{progressPct}% processed</div>
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <StatusBadge status={activeJob.status} />
                    {activeJob.has_zip_pdf && (
                      <a
                        href={api.jobZipUrl(activeJob.id, "pdf")}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-brand-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-brand-600"
                      >
                        <FileArchive className="h-3.5 w-3.5" />
                        All PDFs (ZIP)
                      </a>
                    )}
                    {activeJob.has_zip_docx && (
                      <a
                        href={api.jobZipUrl(activeJob.id, "docx")}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                      >
                        <Download className="h-3.5 w-3.5" />
                        All DOCX (ZIP)
                      </a>
                    )}
                  </div>
                </div>
                <div className="mt-3 h-2 w-full overflow-hidden rounded-full bg-slate-200">
                  <div
                    className="h-full rounded-full bg-brand-600 transition-all"
                    style={{ width: `${progressPct}%` }}
                  />
                </div>
              </div>
            )}

            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-100 bg-slate-50 text-slate-500">
                  <tr>
                    <th className="px-4 py-3 font-medium">#</th>
                    {selectedTemplate.placeholders.slice(0, 6).map((ph) => (
                      <th key={ph} className="px-4 py-3 font-medium">
                        {health?.placeholder_labels?.[ph] || ph}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {mappedRecords.slice(0, 50).map((rec, idx) => (
                    <tr key={idx} className="hover:bg-slate-50/70">
                      <td className="px-4 py-2.5 text-slate-400 tabular-nums">{idx + 1}</td>
                      {selectedTemplate.placeholders.slice(0, 6).map((ph) => (
                        <td key={ph} className="max-w-[200px] truncate px-4 py-2.5 text-slate-800">
                          {rec[ph] || <span className="text-rose-500">Missing</span>}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
              {mappedRecords.length > 50 && (
                <div className="border-t border-slate-100 px-4 py-2.5 text-xs text-slate-500">
                  Showing first 50 of {mappedRecords.length} records.
                </div>
              )}
            </div>
          </div>
        </>
      )}

      {previewModal && (
        <PagePreviewModal
          title={previewModal.title}
          subtitle={previewModal.subtitle}
          pages={previewModal.pages}
          referencePages={previewModal.referencePages}
          onClose={() => setPreviewModal(null)}
        />
      )}
    </div>
  );
};
