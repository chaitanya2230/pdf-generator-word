import React, { useState } from "react";
import {
  CheckCircle2,
  Eye,
  FileArchive,
  FileSpreadsheet,
  Loader2,
  Sparkles,
  UploadCloud,
} from "lucide-react";
import { api } from "../api/client";
import { PagePreviewModal } from "../components/PagePreviewModal";
import { StatusBadge } from "../components/StatusBadge";
import type { PreviewPageImage, WorkOrderJob, WorkOrderParsedSpreadsheet } from "../types";

export const WorkOrderBulk: React.FC = () => {
  const [parsed, setParsed] = useState<WorkOrderParsedSpreadsheet | null>(null);
  const [parsing, setParsing] = useState(false);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewModal, setPreviewModal] = useState<{
    title: string;
    subtitle: string;
    pages: PreviewPageImage[];
    referencePages: PreviewPageImage[];
  } | null>(null);

  const [generating, setGenerating] = useState(false);
  const [job, setJob] = useState<WorkOrderJob | null>(null);
  const [error, setError] = useState<string | null>(null);

  const downloadSampleCsv = () => {
    const csv = [
      "Date,Place,Reference Number,Organization Name,Recipient Address,Attn Name,Attn Designation,Attn Department,Attn Campus,Attn Role,Subject,Project Title,Work Description,Amount",
      '"03 November 2026","Hyderabad","2026/GITAM/WO/11","Gandhi Institute of Technology and Management (GITAM)","Hyderabad Campus,\nRudraram.","Dr. Kunada Dhana Sree Devi","Associate Professor","Department of Artificial Intelligence and Data Science","GITAM Hyderabad Campus","PI","Issue of Work Order for AI Predictive Autoscaling","AI-Driven Predictive Autoscaling Framework","Algorithm design, simulation & benchmark evaluation","150000"',
      '"03 November 2026","Hyderabad","2026/GITAM/WO/11","Gandhi Institute of Technology and Management (GITAM)","Hyderabad Campus,\nRudraram.","Dr. Kireet Muppavaram","Assistant Professor","Department of Artificial Intelligence and Data Science","GITAM Hyderabad Campus","CO-PI","Issue of Work Order for AI Predictive Autoscaling","AI-Driven Predictive Autoscaling Framework","Prototype deployment, documentation & research manuscript","100000"',
      '"05 November 2026","Hyderabad","2026/IIIT/WO/12","International Institute of Information Technology (IIIT-H)","Gachibowli,\nHyderabad - 500032.","Dr. Ananya Rao","Professor","Machine Learning Lab","IIIT Hyderabad","PI","Issue of Work Order for Multilingual Document OCR","Multilingual Indic Document OCR Engine","Dataset curation, model training & inference API","325000"',
    ].join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "harvik_sample_work_orders.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleUpload = async (file: File) => {
    setError(null);
    setJob(null);
    setParsing(true);
    try {
      const res = await api.workOrders.parseBulk(file);
      setParsed(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to parse spreadsheet.");
    } finally {
      setParsing(false);
    }
  };

  const handlePreviewFirst = async () => {
    if (!parsed || parsed.work_orders.length === 0) return;
    setPreviewLoading(true);
    setError(null);
    try {
      const first = parsed.work_orders[0];
      const res = await api.workOrders.preview(first);
      setPreviewModal({
        title: `Work Order Sample — ${first.reference_number}`,
        subtitle: `${first.organization_name} • ${first.items.length} item(s) • ₹${res.total_formatted}`,
        pages: res.pages,
        referencePages: res.reference_pages,
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Preview failed.");
    } finally {
      setPreviewLoading(false);
    }
  };

  const handleGenerateBulk = async () => {
    if (!parsed || parsed.work_orders.length === 0) return;
    setError(null);
    setGenerating(true);
    try {
      const created = await api.workOrders.generate(parsed.work_orders, "bulk_csv");
      setJob(created);

      const poll = async () => {
        const detail = await api.workOrders.getJob(created.id);
        setJob(detail.job);
        if (detail.job.status === "running" || detail.job.status === "queued") {
          setTimeout(poll, 700);
        } else {
          setGenerating(false);
        }
      };
      await poll();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Bulk Work Order generation failed.");
      setGenerating(false);
    }
  };

  const pct =
    job && job.total_count > 0
      ? Math.round(((job.success_count + job.failed_count) / job.total_count) * 100)
      : 0;

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            Bulk Work Order Generation
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Upload CSV/Excel. Rows sharing a Reference Number are automatically grouped into one
            multi-item Work Order with automatic INR totals & words.
          </p>
        </div>

        <button
          onClick={downloadSampleCsv}
          className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 shadow-sm hover:bg-slate-50"
        >
          <FileSpreadsheet className="h-4 w-4 text-emerald-600" />
          Download Sample Work Order CSV
        </button>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          {error}
        </div>
      )}

      <div className="rounded-xl border border-slate-200/80 bg-white p-6 shadow-sm">
        <label className="flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-slate-200 bg-slate-50/70 px-6 py-8 transition hover:border-brand-400 hover:bg-brand-50/30">
          <UploadCloud className="h-8 w-8 text-brand-600" />
          <span className="mt-2 text-sm font-medium text-slate-700">
            {parsing
              ? "Parsing Work Order spreadsheet..."
              : parsed
              ? `Loaded ${parsed.filename}: ${parsed.work_order_count} Work Order(s) from ${parsed.raw_row_count} row(s)`
              : "Click to upload Work Order Excel (.xlsx) or CSV"}
          </span>
          <span className="mt-1 text-xs text-slate-500">
            Supports grouped multi-item rows by Reference Number or single-row Work Orders
          </span>
          <input
            type="file"
            accept=".csv,.xlsx,.xls"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) handleUpload(f);
            }}
          />
        </label>
      </div>

      {parsed && (
        <div className="rounded-xl border border-slate-200/80 bg-white shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-6 py-4">
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                Work Orders Preview ({parsed.work_order_count})
              </h2>
              <p className="text-xs text-slate-500">
                Totals and Indian amount in words computed automatically for every Work Order.
              </p>
            </div>
            <div className="flex items-center gap-2.5">
              <button
                onClick={handlePreviewFirst}
                disabled={previewLoading}
                className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
              >
                {previewLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Eye className="h-4 w-4" />}
                Verify Sample PDF
              </button>
              <button
                onClick={handleGenerateBulk}
                disabled={generating || parsed.work_order_count === 0}
                className="inline-flex items-center gap-2 rounded-lg bg-brand-700 px-4 py-2 text-sm font-medium text-white hover:bg-brand-600"
              >
                {generating ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
                Generate {parsed.work_order_count} Work Orders
              </button>
            </div>
          </div>

          {job && (
            <div className="border-b border-slate-100 bg-slate-50/70 px-6 py-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-3">
                  {job.status === "completed" ? (
                    <CheckCircle2 className="h-5 w-5 text-emerald-600" />
                  ) : (
                    <Loader2 className="h-5 w-5 animate-spin text-brand-600" />
                  )}
                  <div>
                    <div className="text-sm font-semibold text-slate-900">
                      Work Order Batch: {job.success_count} succeeded, {job.failed_count} failed of{" "}
                      {job.total_count}
                    </div>
                    <div className="text-xs text-slate-500">{pct}% completed</div>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge status={job.status} />
                  {job.has_zip_pdf && (
                    <a
                      href={api.workOrders.zipUrl(job.id)}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-brand-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-brand-600"
                    >
                      <FileArchive className="h-3.5 w-3.5" />
                      Download All Work Orders (ZIP)
                    </a>
                  )}
                </div>
              </div>
              <div className="mt-3 h-2 w-full overflow-hidden rounded-full bg-slate-200">
                <div className="h-full rounded-full bg-brand-600 transition-all" style={{ width: `${pct}%` }} />
              </div>
            </div>
          )}

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-100 bg-slate-50 text-slate-500">
                <tr>
                  <th className="px-4 py-3 font-medium">Reference</th>
                  <th className="px-4 py-3 font-medium">Organization</th>
                  <th className="px-4 py-3 font-medium">Deliverables</th>
                  <th className="px-4 py-3 text-right font-medium">Total (INR)</th>
                  <th className="px-4 py-3 font-medium">Amount in Words</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {parsed.work_orders.map((wo, i) => (
                  <tr key={i} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3 font-mono font-medium text-slate-900">
                      {wo.reference_number}
                    </td>
                    <td className="px-4 py-3 text-slate-800">{wo.organization_name}</td>
                    <td className="px-4 py-3 text-slate-600">{wo.items.length} item(s)</td>
                    <td className="px-4 py-3 text-right font-semibold tabular-nums text-brand-700">
                      ₹{wo.total_formatted}
                    </td>
                    <td className="px-4 py-3 italic text-slate-500">{wo.amount_in_words}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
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
