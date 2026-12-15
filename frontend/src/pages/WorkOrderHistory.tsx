import React, { useEffect, useState } from "react";
import { Download, Eye, FileArchive, RefreshCw, Search, Trash2 } from "lucide-react";
import { api } from "../api/client";
import { PagePreviewModal } from "../components/PagePreviewModal";
import { StatusBadge } from "../components/StatusBadge";
import type { PreviewPageImage, WorkOrderDocument, WorkOrderJob } from "../types";

export const WorkOrderHistory: React.FC = () => {
  const [jobs, setJobs] = useState<WorkOrderJob[]>([]);
  const [docs, setDocs] = useState<WorkOrderDocument[]>([]);
  const [search, setSearch] = useState("");
  const [preview, setPreview] = useState<{
    title: string;
    subtitle: string;
    pages: PreviewPageImage[];
  } | null>(null);

  const load = (q = search) => {
    api.workOrders.listJobs().then(setJobs);
    api.workOrders.listDocuments(q).then(setDocs);
  };

  useEffect(() => {
    load("");
  }, []);

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            Work Order History & Downloads
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Independent Work Order batch jobs, generated PDFs, and ZIP downloads.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <div className="relative">
            <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                load(e.target.value);
              }}
              placeholder="Search organization or ref..."
              className="w-60 rounded-lg border border-slate-200 bg-white py-2 pl-9 pr-3 text-sm"
            />
          </div>
          <button
            onClick={() => load(search)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
        </div>
      </div>

      {/* Work Order Jobs */}
      <div className="overflow-hidden rounded-xl border border-slate-200/80 bg-white shadow-sm">
        <div className="border-b border-slate-100 px-5 py-3.5 text-sm font-semibold text-slate-900">
          Work Order Jobs ({jobs.length})
        </div>
        <div className="divide-y divide-slate-100">
          {jobs.length === 0 ? (
            <div className="p-6 text-center text-sm text-slate-500">No Work Order jobs yet.</div>
          ) : (
            jobs.map((j) => (
              <div key={j.id} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3.5">
                <div>
                  <div className="text-sm font-medium text-slate-900">
                    Job {j.id.slice(0, 8)} • <span className="uppercase text-xs text-slate-500">{j.mode}</span>
                  </div>
                  <div className="text-xs text-slate-500">
                    {j.success_count}/{j.total_count} succeeded • {new Date(j.created_at).toLocaleString()}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge status={j.status} />
                  {j.failed_count > 0 && (
                    <button
                      onClick={async () => {
                        await api.workOrders.retryJob(j.id);
                        load(search);
                      }}
                      className="rounded-md border border-amber-200 bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-800"
                    >
                      Retry Failed
                    </button>
                  )}
                  {j.has_zip_pdf && (
                    <a
                      href={api.workOrders.zipUrl(j.id)}
                      className="inline-flex items-center gap-1 rounded-md bg-brand-700 px-2.5 py-1 text-xs font-medium text-white hover:bg-brand-600"
                    >
                      <FileArchive className="h-3.5 w-3.5" />
                      ZIP
                    </a>
                  )}
                  <button
                    onClick={async () => {
                      if (!confirm("Delete this Work Order job?")) return;
                      await api.workOrders.deleteJob(j.id);
                      load(search);
                    }}
                    className="rounded-md p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
      </div>

      {/* Generated Work Order PDFs */}
      <div className="overflow-hidden rounded-xl border border-slate-200/80 bg-white shadow-sm">
        <div className="border-b border-slate-100 px-5 py-3.5 text-sm font-semibold text-slate-900">
          Generated Work Order PDFs ({docs.length})
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-100 bg-slate-50 text-xs uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-5 py-3 font-medium">Reference / Organization</th>
                <th className="px-5 py-3 font-medium">Total (INR)</th>
                <th className="px-5 py-3 font-medium">Status</th>
                <th className="px-5 py-3 text-right font-medium">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {docs.length === 0 ? (
                <tr>
                  <td colSpan={4} className="px-5 py-8 text-center text-sm text-slate-500">
                    No Work Order PDFs found.
                  </td>
                </tr>
              ) : (
                docs.map((d) => (
                  <tr key={d.id} className="hover:bg-slate-50/70">
                    <td className="px-5 py-3">
                      <div className="font-medium text-slate-900">{d.organization_name}</div>
                      <div className="font-mono text-xs text-slate-500">
                        {d.reference_number} • {d.filename_base}.pdf
                      </div>
                    </td>
                    <td className="px-5 py-3 text-xs font-semibold tabular-nums text-brand-700">
                      ₹{d.total_formatted}
                      <div className="font-normal italic text-slate-500">{d.amount_in_words}</div>
                    </td>
                    <td className="px-5 py-3">
                      <StatusBadge status={d.status} />
                    </td>
                    <td className="px-5 py-3">
                      <div className="flex items-center justify-end gap-1.5">
                        {d.has_pdf && (
                          <>
                            <button
                              onClick={async () => {
                                const res = await api.workOrders.previewDocument(d.id);
                                setPreview({
                                  title: `${d.filename_base}.pdf`,
                                  subtitle: `${d.organization_name} • ₹${d.total_formatted}`,
                                  pages: res.pages,
                                });
                              }}
                              className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                            >
                              <Eye className="h-3.5 w-3.5" />
                              Preview
                            </button>
                            <a
                              href={api.workOrders.downloadUrl(d.id)}
                              className="inline-flex items-center gap-1 rounded-md bg-brand-700 px-2.5 py-1 text-xs font-medium text-white hover:bg-brand-600"
                            >
                              <Download className="h-3.5 w-3.5" />
                              PDF
                            </a>
                          </>
                        )}
                        <button
                          onClick={async () => {
                            if (!confirm("Delete this Work Order PDF?")) return;
                            await api.workOrders.deleteDocument(d.id);
                            load(search);
                          }}
                          className="rounded-md p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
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

      {preview && (
        <PagePreviewModal
          title={preview.title}
          subtitle={preview.subtitle}
          pages={preview.pages}
          onClose={() => setPreview(null)}
        />
      )}
    </div>
  );
};
