import React, { useEffect, useState } from "react";
import { CheckCircle2, Save, ShieldCheck, XCircle } from "lucide-react";
import { api } from "../api/client";
import type { HealthInfo, SettingsData } from "../types";

interface Props {
  health: HealthInfo | null;
}

export const Settings: React.FC<Props> = ({ health }) => {
  const [form, setForm] = useState<SettingsData | null>(null);
  const [saving, setSaving] = useState(false);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  useEffect(() => {
    api.getSettings().then(setForm);
  }, []);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form) return;
    setSaving(true);
    setSavedMsg(null);
    try {
      const updated = await api.updateSettings({
        converter_mode: form.converter_mode,
        max_bulk_records: Number(form.max_bulk_records),
        worker_concurrency: Number(form.worker_concurrency),
        ai_provider: form.ai_provider,
        ai_model: form.ai_model,
        ai_api_key: form.ai_api_key,
      });
      setForm(updated);
      setSavedMsg("Settings saved cleanly on backend.");
    } finally {
      setSaving(false);
    }
  };

  if (!form) {
    return <div className="text-sm text-slate-500">Loading settings...</div>;
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Settings</h1>
        <p className="mt-1 text-sm text-slate-500">
          Configure PDF conversion engine, bulk processing limits, optional AI mapping assistant,
          and verify permanent company brand assets.
        </p>
      </div>

      {/* Supabase Cloud Persistence Status */}
      <div className="rounded-xl border border-slate-200/80 bg-white p-6 shadow-sm">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-base font-semibold text-slate-900">
              Supabase PostgreSQL &amp; Private Storage
            </h2>
            <p className="mt-0.5 text-xs text-slate-500">
              Credentials stay strictly on the backend (.env). All generated PDFs and ZIP archives are
              stored in private buckets with signed backend downloads.
            </p>
          </div>
          <span
            className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold ${
              health?.supabase?.tables_ready
                ? "bg-emerald-50 text-emerald-700"
                : health?.supabase?.configured
                ? "bg-amber-50 text-amber-800"
                : "bg-slate-100 text-slate-600"
            }`}
          >
            {health?.supabase?.tables_ready
              ? "Connected (PostgreSQL + Storage)"
              : health?.supabase?.configured
              ? "Connected (Run supabase_schema.sql)"
              : "Local Fallback Mode"}
          </span>
        </div>
      </div>

      {/* Permanent Company Brand Assets Panel */}
      <div className="rounded-xl border border-slate-200/80 bg-white p-6 shadow-sm">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-5 w-5 text-brand-600" />
          <h2 className="text-base font-semibold text-slate-900">
            Official Company Brand Assets (SmartDoc/assets/)
          </h2>
        </div>
        <p className="mt-1 text-xs text-slate-500">
          Fixed permanent assets loaded automatically for every HARVIK offer letter. Never modified
          or replaced synthetically.
        </p>

        <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {health &&
            Object.entries(health.brand_assets).map(([key, info]) => (
              <div
                key={key}
                className={`rounded-lg border p-3 ${
                  info.exists ? "border-emerald-200 bg-emerald-50/50" : "border-rose-200 bg-rose-50"
                }`}
              >
                <div className="flex items-center justify-between">
                  <code className="text-xs font-semibold text-slate-800">{info.filename}</code>
                  {info.exists ? (
                    <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                  ) : (
                    <XCircle className="h-4 w-4 text-rose-600" />
                  )}
                </div>
                <div className="mt-1 text-xs text-slate-500">
                  {info.exists ? `${(info.size / 1024).toFixed(1)} KB` : "Missing from assets/"}
                </div>
              </div>
            ))}
        </div>
      </div>

      {/* Engine & Optional AI Form */}
      <form
        onSubmit={handleSave}
        className="space-y-6 rounded-xl border border-slate-200/80 bg-white p-6 shadow-sm"
      >
        <div className="grid grid-cols-1 gap-5 sm:grid-cols-3">
          <div>
            <label className="block text-xs font-medium text-slate-700">
              DOCX-to-PDF Converter Engine
            </label>
            <select
              value={form.converter_mode}
              onChange={(e) => setForm({ ...form, converter_mode: e.target.value })}
              className="mt-1.5 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
            >
              <option value="auto">Auto (LibreOffice / Word COM / Serverless PyMuPDF)</option>
              <option value="libreoffice" disabled={!form.engines.libreoffice}>
                LibreOffice Headless {form.engines.libreoffice ? "(Available)" : "(Not Installed)"}
              </option>
              <option value="word_com" disabled={!form.engines.word_com}>
                Microsoft Word COM {form.engines.word_com ? "(Available)" : "(Unavailable)"}
              </option>
              <option value="serverless" disabled={!form.engines.serverless_fallback}>
                PyMuPDF Serverless (Carlito){" "}
                {form.engines.serverless_fallback ? "(Available)" : "(Unavailable)"}
              </option>
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700">Max Bulk Records</label>
            <input
              type="number"
              min={1}
              max={5000}
              value={form.max_bulk_records}
              onChange={(e) => setForm({ ...form, max_bulk_records: Number(e.target.value) })}
              className="mt-1.5 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700">Worker Concurrency</label>
            <input
              type="number"
              min={1}
              max={8}
              value={form.worker_concurrency}
              onChange={(e) => setForm({ ...form, worker_concurrency: Number(e.target.value) })}
              className="mt-1.5 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
            />
          </div>
        </div>

        <div className="border-t border-slate-100 pt-5">
          <h3 className="text-sm font-semibold text-slate-900">
            Optional AI Column Mapping Assistant
          </h3>
          <p className="mt-0.5 text-xs text-slate-500">
            100% optional. Core document generation works offline without any AI key. API keys stay
            strictly on the backend.
          </p>

          <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div>
              <label className="block text-xs font-medium text-slate-700">AI Provider</label>
              <select
                value={form.ai_provider}
                onChange={(e) => setForm({ ...form, ai_provider: e.target.value })}
                className="mt-1.5 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
              >
                <option value="none">None (Offline Deterministic)</option>
                <option value="openai">OpenAI</option>
                <option value="gemini">Google Gemini</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700">Model (optional)</label>
              <input
                type="text"
                value={form.ai_model}
                onChange={(e) => setForm({ ...form, ai_model: e.target.value })}
                placeholder="e.g., gpt-4o-mini or gemini-2.0-flash"
                className="mt-1.5 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700">API Key</label>
              <input
                type="password"
                value={form.ai_api_key}
                onChange={(e) => setForm({ ...form, ai_api_key: e.target.value })}
                placeholder="Stored on backend only"
                className="mt-1.5 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
              />
            </div>
          </div>
        </div>

        <div className="flex items-center justify-between border-t border-slate-100 pt-4">
          <div className="text-xs text-emerald-700">{savedMsg}</div>
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-2 rounded-lg bg-brand-700 px-4 py-2 text-sm font-medium text-white shadow-sm hover:bg-brand-600"
          >
            <Save className="h-4 w-4" />
            {saving ? "Saving..." : "Save Settings"}
          </button>
        </div>
      </form>
    </div>
  );
};
