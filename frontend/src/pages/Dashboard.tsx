import React, { useEffect, useState } from "react";
import {
  ArrowRight,
  Briefcase,
  CheckCircle2,
  Download,
  FilePlus2,
  FileText,
  FolderKanban,
  Layers,
  Sparkles,
} from "lucide-react";
import { api } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import type { GeneratedDocument, Job, NavPage } from "../types";

interface Props {
  onNavigate: (page: NavPage) => void;
  onSelectJob?: (jobId: string) => void;
}

export const Dashboard: React.FC<Props> = ({ onNavigate }) => {
  const [stats, setStats] = useState({ total_pdfs: 0, total_templates: 0, total_jobs: 0, failed_docs: 0 });
  const [recentJobs, setRecentJobs] = useState<Job[]>([]);
  const [recentDocs, setRecentDocs] = useState<GeneratedDocument[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .dashboard()
      .then((d) => {
        setStats(d.stats);
        setRecentJobs(d.recent_jobs);
        setRecentDocs(d.recent_documents);
      })
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Dashboard</h1>
          <p className="mt-1 text-sm text-slate-500">
            Generate personalized offer letters & bulk PDFs with 100% template design fidelity.
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          <button
            onClick={() => onNavigate("bulk")}
            className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-700 shadow-sm transition hover:bg-slate-50"
          >
            <FolderKanban className="h-4 w-4 text-slate-500" />
            Bulk Excel/CSV
          </button>
          <button
            onClick={() => onNavigate("create")}
            className="inline-flex items-center gap-2 rounded-lg bg-brand-700 px-4 py-2 text-sm font-medium text-white shadow-sm transition hover:bg-brand-600"
          >
            <Sparkles className="h-4 w-4" />
            Quick Generate
          </button>
        </div>
      </div>

      {/* Two Independent Generator Modules */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200/80 bg-white p-6 shadow-sm">
          <div className="flex items-start justify-between">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-brand-50 text-brand-700">
                <FilePlus2 className="h-5 w-5" />
              </div>
              <div>
                <h2 className="text-base font-semibold text-slate-900">
                  A. Internship Offer Letter Generator
                </h2>
                <p className="text-xs text-slate-500">
                  Master DOCX + 3-page PDF structure • Preserves stamp, signature & watermark
                </p>
              </div>
            </div>
          </div>
          <div className="mt-4 flex flex-wrap gap-2.5">
            <button
              onClick={() => onNavigate("create")}
              className="inline-flex items-center gap-1.5 rounded-lg bg-brand-700 px-3.5 py-2 text-xs font-medium text-white hover:bg-brand-600"
            >
              Create Offer Letter
              <ArrowRight className="h-3.5 w-3.5" />
            </button>
            <button
              onClick={() => onNavigate("bulk")}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Bulk Excel/CSV
            </button>
            <button
              onClick={() => onNavigate("documents")}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Download Center
            </button>
          </div>
        </div>

        <div className="rounded-xl border border-brand-200/80 bg-white p-6 shadow-sm">
          <div className="flex items-start justify-between">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-brand-700 text-white">
                <Briefcase className="h-5 w-5" />
              </div>
              <div>
                <h2 className="text-base font-semibold text-slate-900">
                  B. Work Order Generator
                </h2>
                <p className="text-xs text-slate-500">
                  Master PDF Harvik_WO_02.pdf • Dynamic deliverables, INR totals & words
                </p>
              </div>
            </div>
          </div>
          <div className="mt-4 flex flex-wrap gap-2.5">
            <button
              onClick={() => onNavigate("wo-create")}
              className="inline-flex items-center gap-1.5 rounded-lg bg-brand-700 px-3.5 py-2 text-xs font-medium text-white hover:bg-brand-600"
            >
              Create Work Order
              <ArrowRight className="h-3.5 w-3.5" />
            </button>
            <button
              onClick={() => onNavigate("wo-bulk")}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Bulk Work Orders
            </button>
            <button
              onClick={() => onNavigate("wo-history")}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Work Order History
            </button>
          </div>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-200/80 bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-slate-500">
              Total PDFs Generated
            </span>
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-brand-50 text-brand-600">
              <FileText className="h-4 w-4" />
            </div>
          </div>
          <div className="mt-3 text-3xl font-semibold tabular-nums text-slate-900">
            {loading ? "—" : stats.total_pdfs}
          </div>
          <p className="mt-1 text-xs text-slate-500">Validated & ready for download</p>
        </div>

        <div className="rounded-xl border border-slate-200/80 bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-slate-500">
              Total Templates
            </span>
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600">
              <Layers className="h-4 w-4" />
            </div>
          </div>
          <div className="mt-3 text-3xl font-semibold tabular-nums text-slate-900">
            {loading ? "—" : stats.total_templates}
          </div>
          <p className="mt-1 text-xs text-slate-500">HARVIK Master + custom DOCX/PDF</p>
        </div>

        <div className="rounded-xl border border-slate-200/80 bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-slate-500">
              Generation Jobs
            </span>
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-50 text-emerald-600">
              <CheckCircle2 className="h-4 w-4" />
            </div>
          </div>
          <div className="mt-3 text-3xl font-semibold tabular-nums text-slate-900">
            {loading ? "—" : stats.total_jobs}
          </div>
          <p className="mt-1 text-xs text-slate-500">Single & bulk batch runs</p>
        </div>

        <div className="rounded-xl border border-slate-200/80 bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-slate-500">
              Quick Actions
            </span>
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-amber-50 text-amber-600">
              <FilePlus2 className="h-4 w-4" />
            </div>
          </div>
          <div className="mt-3 flex flex-col gap-1.5">
            <button
              onClick={() => onNavigate("create")}
              className="inline-flex items-center justify-between rounded-md bg-slate-50 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
            >
              <span>Create HARVIK Offer Letter</span>
              <ArrowRight className="h-3.5 w-3.5" />
            </button>
            <button
              onClick={() => onNavigate("templates")}
              className="inline-flex items-center justify-between rounded-md bg-slate-50 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
            >
              <span>Inspect Master Template</span>
              <ArrowRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      </div>

      {/* Two-Column Recent Jobs & Recent Documents */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* Recent Generation Jobs */}
        <div className="rounded-xl border border-slate-200/80 bg-white shadow-sm">
          <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
            <h2 className="text-sm font-semibold text-slate-900">Recent Generation Jobs</h2>
            <button
              onClick={() => onNavigate("history")}
              className="text-xs font-medium text-brand-600 hover:text-brand-700"
            >
              View all
            </button>
          </div>
          <div className="divide-y divide-slate-100">
            {recentJobs.length === 0 ? (
              <div className="p-8 text-center text-sm text-slate-500">
                No generation jobs yet. Start with{" "}
                <button
                  onClick={() => onNavigate("create")}
                  className="font-medium text-brand-600 underline"
                >
                  Quick Generate
                </button>
                .
              </div>
            ) : (
              recentJobs.map((job) => (
                <div key={job.id} className="flex items-center justify-between px-5 py-3.5">
                  <div>
                    <div className="text-sm font-medium text-slate-900">{job.template_name}</div>
                    <div className="mt-0.5 text-xs text-slate-500">
                      {job.success_count}/{job.total_count} succeeded •{" "}
                      {new Date(job.created_at).toLocaleString()}
                    </div>
                  </div>
                  <div className="flex items-center gap-2.5">
                    <StatusBadge status={job.status} />
                    {job.has_zip_pdf && (
                      <a
                        href={api.jobZipUrl(job.id, "pdf")}
                        className="rounded-md border border-slate-200 p-1.5 text-slate-600 hover:bg-slate-50"
                        title="Download PDFs ZIP"
                      >
                        <Download className="h-3.5 w-3.5" />
                      </a>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>

        {/* Recent Documents */}
        <div className="rounded-xl border border-slate-200/80 bg-white shadow-sm">
          <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
            <h2 className="text-sm font-semibold text-slate-900">Recent Documents</h2>
            <button
              onClick={() => onNavigate("documents")}
              className="text-xs font-medium text-brand-600 hover:text-brand-700"
            >
              Download Center
            </button>
          </div>
          <div className="divide-y divide-slate-100">
            {recentDocs.length === 0 ? (
              <div className="p-8 text-center text-sm text-slate-500">
                Generated candidate PDFs will appear here for instant download.
              </div>
            ) : (
              recentDocs.map((doc) => (
                <div key={doc.id} className="flex items-center justify-between px-5 py-3.5">
                  <div className="min-w-0">
                    <div className="truncate text-sm font-medium text-slate-900">
                      {doc.candidate_name}
                    </div>
                    <div className="truncate text-xs text-slate-500">
                      {doc.filename_base}.pdf • {doc.page_count} pages
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <StatusBadge status={doc.status} />
                    {doc.has_pdf && (
                      <a
                        href={api.docDownloadUrl(doc.id, "pdf")}
                        className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                      >
                        <Download className="h-3 w-3" />
                        PDF
                      </a>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
