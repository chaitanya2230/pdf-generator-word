import React, { useEffect, useState } from "react";
import { Download, FileArchive, RefreshCw, Trash2 } from "lucide-react";
import { api } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import type { Job } from "../types";

export const GenerationHistory: React.FC = () => {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [loading, setLoading] = useState(true);

  const load = () => {
    setLoading(true);
    api
      .listJobs()
      .then(setJobs)
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, []);

  const handleRetry = async (jobId: string) => {
    await api.retryFailedJob(jobId);
    load();
  };

  const handleDelete = async (jobId: string) => {
    if (!confirm("Delete this generation job and all its generated files?")) return;
    await api.deleteJob(jobId);
    load();
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            Generation History
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Audit all single and bulk generation runs, retry failed items, or download ZIP archives.
          </p>
        </div>
        <button
          onClick={load}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh
        </button>
      </div>

      <div className="overflow-hidden rounded-xl border border-slate-200/80 bg-white shadow-sm">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-100 bg-slate-50 text-xs uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-5 py-3.5 font-medium">Job / Template</th>
                <th className="px-5 py-3.5 font-medium">Mode</th>
                <th className="px-5 py-3.5 font-medium">Results</th>
                <th className="px-5 py-3.5 font-medium">Status</th>
                <th className="px-5 py-3.5 font-medium">Created</th>
                <th className="px-5 py-3.5 text-right font-medium">Downloads & Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={6} className="px-5 py-10 text-center text-sm text-slate-500">
                    Loading jobs...
                  </td>
                </tr>
              ) : jobs.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-5 py-10 text-center text-sm text-slate-500">
                    No generation jobs recorded yet.
                  </td>
                </tr>
              ) : (
                jobs.map((job) => (
                  <tr key={job.id} className="hover:bg-slate-50/70">
                    <td className="px-5 py-3.5">
                      <div className="font-medium text-slate-900">{job.template_name}</div>
                      <div className="font-mono text-xs text-slate-400">{job.id.slice(0, 12)}</div>
                    </td>
                    <td className="px-5 py-3.5 text-xs uppercase text-slate-600">{job.mode}</td>
                    <td className="px-5 py-3.5 text-xs tabular-nums">
                      <span className="font-semibold text-emerald-700">{job.success_count} ok</span>
                      {job.failed_count > 0 && (
                        <span className="ml-2 font-semibold text-rose-600">
                          {job.failed_count} failed
                        </span>
                      )}
                      <span className="ml-1 text-slate-400">/ {job.total_count}</span>
                    </td>
                    <td className="px-5 py-3.5">
                      <StatusBadge status={job.status} />
                    </td>
                    <td className="px-5 py-3.5 text-xs text-slate-500">
                      {new Date(job.created_at).toLocaleString()}
                    </td>
                    <td className="px-5 py-3.5">
                      <div className="flex items-center justify-end gap-1.5">
                        {job.failed_count > 0 && (
                          <button
                            onClick={() => handleRetry(job.id)}
                            className="inline-flex items-center gap-1 rounded-md border border-amber-200 bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-800 hover:bg-amber-100"
                          >
                            <RefreshCw className="h-3.5 w-3.5" />
                            Retry Failed
                          </button>
                        )}
                        {job.has_zip_pdf && (
                          <a
                            href={api.jobZipUrl(job.id, "pdf")}
                            className="inline-flex items-center gap-1 rounded-md bg-brand-700 px-2.5 py-1 text-xs font-medium text-white hover:bg-brand-600"
                          >
                            <FileArchive className="h-3.5 w-3.5" />
                            PDFs ZIP
                          </a>
                        )}
                        {job.has_zip_docx && (
                          <a
                            href={api.jobZipUrl(job.id, "docx")}
                            className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                          >
                            <Download className="h-3.5 w-3.5" />
                            DOCX ZIP
                          </a>
                        )}
                        <button
                          onClick={() => handleDelete(job.id)}
                          className="rounded-md p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                          title="Delete job"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
