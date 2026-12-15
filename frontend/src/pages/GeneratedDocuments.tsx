import React, { useEffect, useState } from "react";
import { Download, Eye, Search, Trash2 } from "lucide-react";
import { api } from "../api/client";
import { PagePreviewModal } from "../components/PagePreviewModal";
import { StatusBadge } from "../components/StatusBadge";
import type { GeneratedDocument, PreviewPageImage } from "../types";

export const GeneratedDocuments: React.FC = () => {
  const [docs, setDocs] = useState<GeneratedDocument[]>([]);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [preview, setPreview] = useState<{
    title: string;
    subtitle: string;
    pages: PreviewPageImage[];
  } | null>(null);

  const load = (q = search) => {
    setLoading(true);
    api
      .listDocuments(q)
      .then(setDocs)
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load("");
  }, []);

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    load(search);
  };

  const handlePreview = async (doc: GeneratedDocument) => {
    const res = await api.previewDocument(doc.id);
    setPreview({
      title: `${doc.filename_base}.pdf`,
      subtitle: `${doc.candidate_name} • ${doc.page_count} pages`,
      pages: res.pages,
    });
  };

  const handleDelete = async (doc: GeneratedDocument) => {
    if (!confirm(`Delete generated files for ${doc.candidate_name}?`)) return;
    await api.deleteDocument(doc.id);
    load(search);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            Generated Documents
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Download Center — Search, preview, and download individual PDFs or editable DOCX files.
          </p>
        </div>

        <form onSubmit={handleSearch} className="flex items-center gap-2">
          <div className="relative">
            <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                load(e.target.value);
              }}
              placeholder="Search candidate name or ref..."
              className="w-64 rounded-lg border border-slate-200 bg-white py-2 pl-9 pr-3 text-sm focus:border-brand-500 focus:outline-none"
            />
          </div>
        </form>
      </div>

      <div className="overflow-hidden rounded-xl border border-slate-200/80 bg-white shadow-sm">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-100 bg-slate-50 text-xs uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-5 py-3.5 font-medium">Candidate</th>
                <th className="px-5 py-3.5 font-medium">Filename</th>
                <th className="px-5 py-3.5 font-medium">Pages</th>
                <th className="px-5 py-3.5 font-medium">Status</th>
                <th className="px-5 py-3.5 font-medium">Created</th>
                <th className="px-5 py-3.5 text-right font-medium">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={6} className="px-5 py-10 text-center text-sm text-slate-500">
                    Loading documents...
                  </td>
                </tr>
              ) : docs.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-5 py-10 text-center text-sm text-slate-500">
                    No generated documents found.
                  </td>
                </tr>
              ) : (
                docs.map((doc) => (
                  <tr key={doc.id} className="hover:bg-slate-50/70">
                    <td className="px-5 py-3.5">
                      <div className="font-medium text-slate-900">{doc.candidate_name}</div>
                      {doc.offer_reference && (
                        <div className="text-xs text-slate-500">{doc.offer_reference}</div>
                      )}
                    </td>
                    <td className="px-5 py-3.5 font-mono text-xs text-slate-600">
                      {doc.filename_base}.pdf
                    </td>
                    <td className="px-5 py-3.5 text-xs text-slate-600 tabular-nums">
                      {doc.page_count || "—"}
                    </td>
                    <td className="px-5 py-3.5">
                      <StatusBadge status={doc.status} />
                      {doc.error_message && (
                        <div className="mt-1 max-w-xs truncate text-xs text-rose-600">
                          {doc.error_message}
                        </div>
                      )}
                    </td>
                    <td className="px-5 py-3.5 text-xs text-slate-500">
                      {new Date(doc.created_at).toLocaleString()}
                    </td>
                    <td className="px-5 py-3.5">
                      <div className="flex items-center justify-end gap-1.5">
                        {doc.has_pdf && (
                          <>
                            <button
                              onClick={() => handlePreview(doc)}
                              className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                            >
                              <Eye className="h-3.5 w-3.5" />
                              Preview
                            </button>
                            <a
                              href={api.docDownloadUrl(doc.id, "pdf")}
                              className="inline-flex items-center gap-1 rounded-md bg-brand-700 px-2.5 py-1 text-xs font-medium text-white hover:bg-brand-600"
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
                        <button
                          onClick={() => handleDelete(doc)}
                          className="rounded-md p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                          title="Delete document"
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
