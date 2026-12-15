import React, { useEffect, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Download,
  Eye,
  FileArchive,
  Loader2,
  Plus,
  Sparkles,
  Trash2,
} from "lucide-react";
import { api } from "../api/client";
import { PagePreviewModal } from "../components/PagePreviewModal";
import { StatusBadge } from "../components/StatusBadge";
import type { GeneratedDocument, HealthInfo, Job, PreviewPageImage, Template } from "../types";

interface Props {
  health: HealthInfo | null;
}

export const CreateDocument: React.FC<Props> = ({ health }) => {
  const [templates, setTemplates] = useState<Template[]>([]);
  const [selectedId, setSelectedId] = useState<string>("");
  const [records, setRecords] = useState<Record<string, string>[]>([]);
  const [activeIdx, setActiveIdx] = useState(0);

  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewData, setPreviewData] = useState<{
    pages: PreviewPageImage[];
    referencePages: PreviewPageImage[];
    title: string;
    subtitle: string;
  } | null>(null);

  const [generating, setGenerating] = useState(false);
  const [currentJob, setCurrentJob] = useState<Job | null>(null);
  const [jobDocs, setJobDocs] = useState<GeneratedDocument[]>([]);
  const [error, setError] = useState<string | null>(null);

  const selectedTemplate = templates.find((t) => t.id === selectedId) || null;

  const buildBlankRecord = (tmpl: Template): Record<string, string> => {
    const rec: Record<string, string> = {};
    const defaults = tmpl.is_harvik_master ? health?.harvik_defaults || {} : {};
    for (const ph of tmpl.placeholders) {
      rec[ph] = defaults[ph] || "";
    }
    return rec;
  };

  useEffect(() => {
    api.listTemplates().then((list) => {
      setTemplates(list);
      if (list.length > 0) {
        const first = list[0];
        setSelectedId(first.id);
        setRecords([buildBlankRecord(first)]);
      }
    });
  }, []);

  const handleTemplateChange = (id: string) => {
    setSelectedId(id);
    const tmpl = templates.find((t) => t.id === id);
    if (tmpl) {
      setRecords([buildBlankRecord(tmpl)]);
      setActiveIdx(0);
    }
    setCurrentJob(null);
    setJobDocs([]);
    setError(null);
  };

  const handleFieldChange = (field: string, value: string) => {
    setRecords((prev) =>
      prev.map((rec, i) => (i === activeIdx ? { ...rec, [field]: value } : rec))
    );
  };

  const addCandidate = () => {
    if (!selectedTemplate) return;
    const base = records[activeIdx] || buildBlankRecord(selectedTemplate);
    const nextRec = {
      ...base,
      candidate_name: "",
      candidate_address: "",
      offer_reference: base.offer_reference
        ? base.offer_reference.replace(/(\d+)$/, (m) => String(Number(m) + records.length))
        : "",
    };
    setRecords((prev) => [...prev, nextRec]);
    setActiveIdx(records.length);
  };

  const removeCandidate = (idx: number) => {
    if (records.length <= 1) return;
    setRecords((prev) => prev.filter((_, i) => i !== idx));
    setActiveIdx((cur) => Math.max(0, cur >= idx ? cur - 1 : cur));
  };

  const handleLivePreview = async () => {
    if (!selectedTemplate) return;
    setError(null);
    setPreviewLoading(true);
    try {
      const rec = records[activeIdx];
      const res = await api.previewSample(selectedTemplate.id, rec);
      setPreviewData({
        pages: res.pages,
        referencePages: res.reference_pages,
        title: `Live Preview — ${rec.candidate_name || "Sample Candidate"}`,
        subtitle: `${res.validation.page_count} pages • ${res.replacements} fields populated${
          res.validation.unreplaced_placeholders.length
            ? ` • Unreplaced: ${res.validation.unreplaced_placeholders.join(", ")}`
            : " • All fields verified"
        }`,
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to generate preview.");
    } finally {
      setPreviewLoading(false);
    }
  };

  const handleGenerate = async () => {
    if (!selectedTemplate) return;
    setError(null);
    setGenerating(true);
    setCurrentJob(null);
    setJobDocs([]);
    try {
      const mode = records.length === 1 ? "single" : "manual_multi";
      const job = await api.generate({
        template_id: selectedTemplate.id,
        records,
        mode,
        filename_prefix: selectedTemplate.is_harvik_master ? "Internship_Offer" : "Document",
      });
      setCurrentJob(job);

      const poll = async () => {
        const detail = await api.getJob(job.id);
        setCurrentJob(detail.job);
        setJobDocs(detail.documents);
        if (detail.job.status === "running" || detail.job.status === "queued") {
          setTimeout(poll, 900);
        } else {
          setGenerating(false);
        }
      };
      await poll();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Generation failed.");
      setGenerating(false);
    }
  };

  const activeRecord = records[activeIdx] || {};
  const labels = health?.placeholder_labels || {};

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Create Document</h1>
          <p className="mt-1 text-sm text-slate-500">
            Option A — Manual entry for 1 or multiple candidates with live page-by-page preview.
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          <button
            onClick={handleLivePreview}
            disabled={!selectedTemplate || previewLoading}
            className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-700 shadow-sm transition hover:bg-slate-50 disabled:opacity-50"
          >
            {previewLoading ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Eye className="h-4 w-4 text-slate-500" />
            )}
            Live Preview
          </button>
          <button
            onClick={handleGenerate}
            disabled={!selectedTemplate || generating}
            className="inline-flex items-center gap-2 rounded-lg bg-brand-700 px-4 py-2 text-sm font-medium text-white shadow-sm transition hover:bg-brand-600 disabled:opacity-50"
          >
            {generating ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Sparkles className="h-4 w-4" />
            )}
            Generate {records.length} {records.length === 1 ? "PDF" : "PDFs"}
          </button>
        </div>
      </div>

      {error && (
        <div className="flex items-start gap-2.5 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Left: Template + Candidate List */}
        <div className="space-y-4 lg:col-span-4">
          <div className="rounded-xl border border-slate-200/80 bg-white p-5 shadow-sm">
            <label className="block text-xs font-semibold uppercase tracking-wider text-slate-500">
              Select Template
            </label>
            <select
              value={selectedId}
              onChange={(e) => handleTemplateChange(e.target.value)}
              className="mt-2 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 focus:border-brand-500 focus:outline-none"
            >
              {templates.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name} ({t.kind.toUpperCase()})
                </option>
              ))}
            </select>
            {selectedTemplate && (
              <p className="mt-2 text-xs text-slate-500">
                {selectedTemplate.placeholders.length} dynamic fields • {selectedTemplate.page_count}{" "}
                pages
              </p>
            )}
          </div>

          <div className="rounded-xl border border-slate-200/80 bg-white p-5 shadow-sm">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                Candidates ({records.length})
              </span>
              <button
                onClick={addCandidate}
                className="inline-flex items-center gap-1 rounded-md bg-brand-50 px-2.5 py-1 text-xs font-medium text-brand-700 hover:bg-brand-100"
              >
                <Plus className="h-3.5 w-3.5" />
                Add Candidate
              </button>
            </div>

            <div className="mt-3 space-y-2">
              {records.map((rec, idx) => (
                <div
                  key={idx}
                  onClick={() => setActiveIdx(idx)}
                  className={`flex cursor-pointer items-center justify-between rounded-lg border px-3 py-2.5 transition ${
                    idx === activeIdx
                      ? "border-brand-500 bg-brand-50/60"
                      : "border-slate-200 hover:bg-slate-50"
                  }`}
                >
                  <div className="min-w-0">
                    <div className="truncate text-sm font-medium text-slate-900">
                      {rec.candidate_name?.trim() || `Candidate #${idx + 1}`}
                    </div>
                    <div className="truncate text-xs text-slate-500">
                      {rec.internship_role || rec.offer_reference || "Pending details"}
                    </div>
                  </div>
                  {records.length > 1 && (
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        removeCandidate(idx);
                      }}
                      className="rounded p-1 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                      title="Remove candidate"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  )}
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Right: Dynamic Form */}
        <div className="space-y-6 lg:col-span-8">
          <div className="rounded-xl border border-slate-200/80 bg-white p-6 shadow-sm">
            <div className="mb-5 flex items-center justify-between border-b border-slate-100 pb-4">
              <div>
                <h2 className="text-base font-semibold text-slate-900">
                  Candidate #{activeIdx + 1} Details
                </h2>
                <p className="text-xs text-slate-500">
                  Candidate name updates automatically across recipient, greeting, acknowledgement,
                  and signature block.
                </p>
              </div>
              <span className="rounded-md bg-slate-100 px-2.5 py-1 text-xs font-mono text-slate-600">
                {selectedTemplate?.placeholders.length ?? 0} fields
              </span>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              {(selectedTemplate?.placeholders || []).map((ph) => {
                const label = labels[ph] || ph.replace(/_/g, " ");
                const isWide =
                  ph === "candidate_address" || ph === "work_location" || ph === "stipend";
                return (
                  <div key={ph} className={isWide ? "sm:col-span-2" : ""}>
                    <label className="mb-1.5 flex items-center justify-between text-xs font-medium text-slate-700">
                      <span className="capitalize">{label}</span>
                      <code className="text-[11px] text-slate-400">{`{{${ph}}}`}</code>
                    </label>
                    <input
                      type="text"
                      value={activeRecord[ph] || ""}
                      onChange={(e) => handleFieldChange(ph, e.target.value)}
                      placeholder={`Enter ${label.toLowerCase()}...`}
                      className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/15"
                    />
                  </div>
                );
              })}
            </div>
          </div>

          {/* Generated Results */}
          {currentJob && (
            <div className="rounded-xl border border-slate-200/80 bg-white p-6 shadow-sm">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
                <div className="flex items-center gap-3">
                  <CheckCircle2 className="h-5 w-5 text-emerald-600" />
                  <div>
                    <h3 className="text-sm font-semibold text-slate-900">
                      Generation Output ({currentJob.success_count}/{currentJob.total_count})
                    </h3>
                    <p className="text-xs text-slate-500">Job ID: {currentJob.id.slice(0, 8)}</p>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge status={currentJob.status} />
                  {currentJob.has_zip_pdf && (
                    <a
                      href={api.jobZipUrl(currentJob.id, "pdf")}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-brand-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-brand-600"
                    >
                      <FileArchive className="h-3.5 w-3.5" />
                      Download All PDFs (ZIP)
                    </a>
                  )}
                </div>
              </div>

              <div className="mt-4 divide-y divide-slate-100">
                {jobDocs.map((doc) => (
                  <div key={doc.id} className="flex items-center justify-between py-3">
                    <div>
                      <div className="text-sm font-medium text-slate-900">{doc.candidate_name}</div>
                      <div className="text-xs text-slate-500">
                        {doc.filename_base}.pdf • {doc.page_count} pages
                      </div>
                      {doc.error_message && (
                        <div className="mt-1 text-xs text-rose-600">{doc.error_message}</div>
                      )}
                    </div>
                    <div className="flex items-center gap-2">
                      <StatusBadge status={doc.status} />
                      {doc.has_pdf && (
                        <>
                          <button
                            onClick={async () => {
                              const prev = await api.previewDocument(doc.id);
                              setPreviewData({
                                pages: prev.pages,
                                referencePages: [],
                                title: `${doc.filename_base}.pdf`,
                                subtitle: `${doc.candidate_name} • ${doc.page_count} pages`,
                              });
                            }}
                            className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                          >
                            <Eye className="h-3.5 w-3.5" />
                            Preview
                          </button>
                          <a
                            href={api.docDownloadUrl(doc.id, "pdf")}
                            className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                          >
                            <Download className="h-3.5 w-3.5" />
                            PDF
                          </a>
                        </>
                      )}
                      {doc.has_docx && (
                        <a
                          href={api.docDownloadUrl(doc.id, "docx")}
                          className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                        >
                          <Download className="h-3.5 w-3.5" />
                          DOCX
                        </a>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>

      {previewData && (
        <PagePreviewModal
          title={previewData.title}
          subtitle={previewData.subtitle}
          pages={previewData.pages}
          referencePages={previewData.referencePages}
          onClose={() => setPreviewData(null)}
        />
      )}
    </div>
  );
};
