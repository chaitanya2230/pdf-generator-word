import React, { useEffect, useState } from "react";
import { Eye, FileText, Lock, Plus, Trash2, Upload } from "lucide-react";
import { api } from "../api/client";
import { PagePreviewModal } from "../components/PagePreviewModal";
import type { PreviewPageImage, Template } from "../types";

export const TemplateLibrary: React.FC = () => {
  const [templates, setTemplates] = useState<Template[]>([]);
  const [uploading, setUploading] = useState(false);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [preview, setPreview] = useState<{
    title: string;
    subtitle: string;
    pages: PreviewPageImage[];
  } | null>(null);

  const load = () => api.listTemplates().then(setTemplates);

  useEffect(() => {
    load();
  }, []);

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return;
    setError(null);
    setUploading(true);
    try {
      await api.uploadTemplate(file, name, description);
      setFile(null);
      setName("");
      setDescription("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setUploading(false);
    }
  };

  const handleInspect = async (tmpl: Template) => {
    try {
      const res = await api.inspectTemplate(tmpl.id);
      setPreview({
        title: tmpl.name,
        subtitle: `${tmpl.kind.toUpperCase()} • ${tmpl.placeholders.length} detected placeholders • ${tmpl.page_count} pages`,
        pages: res.preview_pages,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not inspect template.");
    }
  };

  const handleDelete = async (tmpl: Template) => {
    if (!confirm(`Delete template "${tmpl.name}"?`)) return;
    try {
      await api.deleteTemplate(tmpl.id);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed.");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Template Library</h1>
        <p className="mt-1 text-sm text-slate-500">
          Manage your HARVIK master internship template and upload custom DOCX or PDF templates.
        </p>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          {error}
        </div>
      )}

      {/* Upload Card */}
      <form
        onSubmit={handleUpload}
        className="rounded-xl border border-slate-200/80 bg-white p-6 shadow-sm"
      >
        <h2 className="text-sm font-semibold text-slate-900">Upload New Template (DOCX or PDF)</h2>
        <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-600">Template Name</label>
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g., Experience Certificate"
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm focus:border-brand-500 focus:outline-none"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-600">Description</label>
            <input
              type="text"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Optional description"
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm focus:border-brand-500 focus:outline-none"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-600">
              Template File (.docx / .pdf)
            </label>
            <input
              type="file"
              accept=".docx,.pdf"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
              className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-sm file:mr-3 file:rounded-md file:border-0 file:bg-brand-50 file:px-2.5 file:py-1 file:text-xs file:font-medium file:text-brand-700"
            />
          </div>
        </div>
        <div className="mt-4 flex justify-end">
          <button
            type="submit"
            disabled={!file || uploading}
            className="inline-flex items-center gap-2 rounded-lg bg-brand-700 px-4 py-2 text-sm font-medium text-white shadow-sm hover:bg-brand-600 disabled:opacity-50"
          >
            <Upload className="h-4 w-4" />
            {uploading ? "Inspecting & Saving..." : "Upload Template"}
          </button>
        </div>
      </form>

      {/* Template Grid */}
      <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
        {templates.map((t) => (
          <div
            key={t.id}
            className="flex flex-col justify-between rounded-xl border border-slate-200/80 bg-white p-6 shadow-sm"
          >
            <div>
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-center gap-3">
                  <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-brand-50 text-brand-600">
                    <FileText className="h-5 w-5" />
                  </div>
                  <div>
                    <div className="flex items-center gap-2">
                      <h3 className="text-base font-semibold text-slate-900">{t.name}</h3>
                      {t.is_harvik_master && (
                        <span className="inline-flex items-center gap-1 rounded-full bg-brand-50 px-2 py-0.5 text-[11px] font-semibold text-brand-700">
                          <Lock className="h-3 w-3" />
                          Master
                        </span>
                      )}
                    </div>
                    <p className="text-xs text-slate-500">
                      {t.kind.toUpperCase()} • {t.page_count} pages •{" "}
                      {(t.file_size / 1024).toFixed(1)} KB
                    </p>
                  </div>
                </div>
              </div>

              {t.description && (
                <p className="mt-3 text-sm leading-relaxed text-slate-600">{t.description}</p>
              )}

              <div className="mt-4">
                <div className="text-xs font-medium text-slate-500">
                  Detected Placeholders ({t.placeholders.length})
                </div>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {t.placeholders.length === 0 ? (
                    <span className="text-xs text-slate-400">No {`{{placeholders}}`} detected</span>
                  ) : (
                    t.placeholders.map((ph) => (
                      <code
                        key={ph}
                        className="rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-xs text-slate-700"
                      >
                        {`{{${ph}}}`}
                      </code>
                    ))
                  )}
                </div>
              </div>
            </div>

            <div className="mt-5 flex items-center justify-end gap-2 border-t border-slate-100 pt-4">
              <button
                onClick={() => handleInspect(t)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                <Eye className="h-3.5 w-3.5" />
                Preview Pages
              </button>
              {!t.is_harvik_master && (
                <button
                  onClick={() => handleDelete(t)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-rose-200 bg-white px-3 py-1.5 text-xs font-medium text-rose-600 hover:bg-rose-50"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                  Delete
                </button>
              )}
            </div>
          </div>
        ))}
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
