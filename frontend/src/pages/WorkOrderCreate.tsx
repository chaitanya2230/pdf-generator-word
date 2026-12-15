import React, { useEffect, useState } from "react";
import {
  AlertCircle,
  ArrowDown,
  ArrowUp,
  BookmarkPlus,
  Briefcase,
  CheckCircle2,
  Download,
  Eye,
  Loader2,
  Plus,
  RotateCcw,
  Sparkles,
  Trash2,
} from "lucide-react";
import { api } from "../api/client";
import { PagePreviewModal } from "../components/PagePreviewModal";
import { StatusBadge } from "../components/StatusBadge";
import type {
  AttnContact,
  PreviewPageImage,
  TermsPreset,
  WorkOrderDocument,
  WorkOrderHealth,
  WorkOrderItem,
  WorkOrderPayload,
  WorkOrderTerm,
} from "../types";

export const WorkOrderCreate: React.FC = () => {
  const [woHealth, setWoHealth] = useState<WorkOrderHealth | null>(null);
  const [form, setForm] = useState<WorkOrderPayload | null>(null);
  const [presets, setPresets] = useState<TermsPreset[]>([]);
  const [selectedPresetId, setSelectedPresetId] = useState("default-harvik-wo");
  const [newPresetName, setNewPresetName] = useState("");
  const [savingPreset, setSavingPreset] = useState(false);
  const [calc, setCalc] = useState({ total_formatted: "2,50,000", amount_in_words: "Rupees Two Lakh Fifty Thousand Only" });

  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewModal, setPreviewModal] = useState<{
    title: string;
    subtitle: string;
    pages: PreviewPageImage[];
    referencePages: PreviewPageImage[];
  } | null>(null);

  const [generating, setGenerating] = useState(false);
  const [generatedDoc, setGeneratedDoc] = useState<WorkOrderDocument | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadPresets = () => {
    api.workOrders.listPresets().then(setPresets).catch(() => null);
  };

  useEffect(() => {
    api.workOrders.health().then((h) => {
      setWoHealth(h);
      setForm(structuredClone(h.defaults));
      recalc(h.defaults.items);
    });
    loadPresets();
  }, []);

  const recalc = (items: WorkOrderItem[]) => {
    api.workOrders.calculate(items).then(setCalc).catch(() => null);
  };

  if (!form) {
    return <div className="text-sm text-slate-500">Loading Work Order workspace...</div>;
  }

  const updateAttn = (idx: number, field: keyof AttnContact, val: string) => {
    const next = form.attn_contacts.map((c, i) => (i === idx ? { ...c, [field]: val } : c));
    setForm({ ...form, attn_contacts: next });
  };

  const addAttn = () => {
    setForm({
      ...form,
      attn_contacts: [
        ...form.attn_contacts,
        { name: "", designation: "", department: "", institution_campus: "", role: "" },
      ],
    });
  };

  const removeAttn = (idx: number) => {
    if (form.attn_contacts.length <= 1) return;
    setForm({ ...form, attn_contacts: form.attn_contacts.filter((_, i) => i !== idx) });
  };

  const updateItem = (idx: number, field: keyof WorkOrderItem, val: string) => {
    const next = form.items.map((it, i) => (i === idx ? { ...it, [field]: val } : it));
    setForm({ ...form, items: next });
    if (field === "amount") recalc(next);
  };

  const addItem = () => {
    const next = [
      ...form.items,
      { sno: String(form.items.length + 1).padStart(2, "0"), description: "", amount: "0" },
    ];
    setForm({ ...form, items: next });
    recalc(next);
  };

  const removeItem = (idx: number) => {
    if (form.items.length <= 1) return;
    const next = form.items
      .filter((_, i) => i !== idx)
      .map((it, i) => ({ ...it, sno: String(i + 1).padStart(2, "0") }));
    setForm({ ...form, items: next });
    recalc(next);
  };

  // Terms & Conditions management
  const updateTerm = (idx: number, patch: Partial<WorkOrderTerm>) => {
    const next = form.terms_conditions.map((t, i) => (i === idx ? { ...t, ...patch } : t));
    setForm({ ...form, terms_conditions: next });
  };

  const addTerm = (kind: "numbered" | "paragraph") => {
    setForm({
      ...form,
      terms_conditions: [
        ...form.terms_conditions,
        {
          kind,
          label: kind === "numbered" ? "Additional Clause:" : "",
          text: "",
        },
      ],
    });
  };

  const removeTerm = (idx: number) => {
    setForm({
      ...form,
      terms_conditions: form.terms_conditions.filter((_, i) => i !== idx),
    });
  };

  const moveTerm = (idx: number, dir: -1 | 1) => {
    const target = idx + dir;
    if (target < 0 || target >= form.terms_conditions.length) return;
    const next = [...form.terms_conditions];
    [next[idx], next[target]] = [next[target], next[idx]];
    setForm({ ...form, terms_conditions: next });
  };

  const applyPreset = (presetId: string) => {
    setSelectedPresetId(presetId);
    const p = presets.find((x) => x.id === presetId);
    if (p) {
      setForm({ ...form, terms_conditions: structuredClone(p.terms_conditions) });
    }
  };

  const handleSavePreset = async () => {
    if (!newPresetName.trim() || form.terms_conditions.length === 0) return;
    setSavingPreset(true);
    try {
      const saved = await api.workOrders.savePreset(newPresetName.trim(), form.terms_conditions);
      setNewPresetName("");
      await loadPresets();
      setSelectedPresetId(saved.id);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save preset.");
    } finally {
      setSavingPreset(false);
    }
  };

  const handleDeletePreset = async () => {
    const cur = presets.find((x) => x.id === selectedPresetId);
    if (!cur || cur.is_default) return;
    await api.workOrders.deletePreset(cur.id);
    setSelectedPresetId("default-harvik-wo");
    loadPresets();
  };

  const resetTermsToDefault = () => {
    if (woHealth?.default_terms) {
      setForm({ ...form, terms_conditions: structuredClone(woHealth.default_terms) });
      setSelectedPresetId("default-harvik-wo");
    }
  };

  const handlePreview = async () => {
    setError(null);
    setPreviewLoading(true);
    try {
      const res = await api.workOrders.preview(form);
      setPreviewModal({
        title: `Work Order Preview — ${form.reference_number || "Draft"}`,
        subtitle: `${res.validation.page_count} page(s) • Total: ₹${res.total_formatted} (${res.amount_in_words})`,
        pages: res.pages,
        referencePages: res.reference_pages,
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Preview generation failed.");
    } finally {
      setPreviewLoading(false);
    }
  };

  const handleGenerate = async () => {
    setError(null);
    setGenerating(true);
    setGeneratedDoc(null);
    try {
      const job = await api.workOrders.generate([form], "single");
      const detail = await api.workOrders.getJob(job.id);
      if (detail.documents.length > 0) {
        const doc = detail.documents[0];
        if (doc.status === "failed") {
          setError(doc.error_message || "Work Order generation failed.");
        } else {
          setGeneratedDoc(doc);
        }
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Work Order generation failed.");
    } finally {
      setGenerating(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-700 text-white shadow-sm">
            <Briefcase className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
              Create Work Order
            </h1>
            <p className="mt-0.5 text-sm text-slate-500">
              Master template: Harvik_WO_02.pdf • Dynamic deliverables, INR totals & words.
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2.5">
          <button
            onClick={handlePreview}
            disabled={previewLoading}
            className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-700 shadow-sm hover:bg-slate-50"
          >
            {previewLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Eye className="h-4 w-4" />}
            Preview vs Reference
          </button>
          <button
            onClick={handleGenerate}
            disabled={generating}
            className="inline-flex items-center gap-2 rounded-lg bg-brand-700 px-4 py-2 text-sm font-medium text-white shadow-sm hover:bg-brand-600"
          >
            {generating ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
            Generate Work Order PDF
          </button>
        </div>
      </div>

      {error && (
        <div className="flex items-start gap-2.5 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Section 1: Document Information */}
      <section className="rounded-xl border border-slate-200/80 bg-white p-6 shadow-sm">
        <h2 className="text-sm font-semibold text-slate-900">1. Document Information</h2>
        <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-600">Date</label>
            <input
              type="text"
              value={form.date}
              onChange={(e) => setForm({ ...form, date: e.target.value })}
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-600">Place</label>
            <input
              type="text"
              value={form.place}
              onChange={(e) => setForm({ ...form, place: e.target.value })}
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-600">Reference Number</label>
            <input
              type="text"
              value={form.reference_number}
              onChange={(e) => setForm({ ...form, reference_number: e.target.value })}
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
            />
          </div>
        </div>
      </section>

      {/* Section 2: Recipient Information */}
      <section className="rounded-xl border border-slate-200/80 bg-white p-6 shadow-sm">
        <h2 className="text-sm font-semibold text-slate-900">2. Recipient Information</h2>
        <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-600">
              To – Organization / Institution Name
            </label>
            <input
              type="text"
              value={form.organization_name}
              onChange={(e) => setForm({ ...form, organization_name: e.target.value })}
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-600">
              Recipient Address (multiline supported)
            </label>
            <textarea
              rows={2}
              value={form.recipient_address}
              onChange={(e) => setForm({ ...form, recipient_address: e.target.value })}
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
            />
          </div>
        </div>
      </section>

      {/* Section 3: Attn Information */}
      <section className="rounded-xl border border-slate-200/80 bg-white p-6 shadow-sm">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">3. Attn Information</h2>
            <p className="text-xs text-slate-500">Add PI, CO-PI, or additional contact persons.</p>
          </div>
          <button
            onClick={addAttn}
            className="inline-flex items-center gap-1 rounded-md bg-brand-50 px-3 py-1.5 text-xs font-medium text-brand-700 hover:bg-brand-100"
          >
            <Plus className="h-3.5 w-3.5" />
            Add Attn Contact
          </button>
        </div>

        <div className="mt-4 space-y-4">
          {form.attn_contacts.map((c, idx) => (
            <div key={idx} className="rounded-lg border border-slate-200 bg-slate-50/50 p-4">
              <div className="mb-3 flex items-center justify-between">
                <span className="text-xs font-semibold text-slate-700">Person {idx + 1}</span>
                {form.attn_contacts.length > 1 && (
                  <button
                    onClick={() => removeAttn(idx)}
                    className="inline-flex items-center gap-1 text-xs text-rose-600 hover:underline"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                    Remove
                  </button>
                )}
              </div>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
                <input
                  type="text"
                  placeholder="Person Name"
                  value={c.name}
                  onChange={(e) => updateAttn(idx, "name", e.target.value)}
                  className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm"
                />
                <input
                  type="text"
                  placeholder="Designation"
                  value={c.designation}
                  onChange={(e) => updateAttn(idx, "designation", e.target.value)}
                  className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm"
                />
                <input
                  type="text"
                  placeholder="Department"
                  value={c.department}
                  onChange={(e) => updateAttn(idx, "department", e.target.value)}
                  className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm"
                />
                <input
                  type="text"
                  placeholder="Institution / Campus"
                  value={c.institution_campus}
                  onChange={(e) => updateAttn(idx, "institution_campus", e.target.value)}
                  className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm"
                />
                <input
                  type="text"
                  placeholder="Role (PI / CO-PI)"
                  value={c.role}
                  onChange={(e) => updateAttn(idx, "role", e.target.value)}
                  className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm"
                />
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Section 4: Subject & Project Details */}
      <section className="rounded-xl border border-slate-200/80 bg-white p-6 shadow-sm">
        <h2 className="text-sm font-semibold text-slate-900">4. Subject & Project Details</h2>
        <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div className="sm:col-span-2">
            <label className="mb-1 block text-xs font-medium text-slate-600">
              Work Order Subject
            </label>
            <input
              type="text"
              value={form.subject}
              onChange={(e) => setForm({ ...form, subject: e.target.value })}
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-600">Greeting</label>
            <input
              type="text"
              value={form.greeting}
              onChange={(e) => setForm({ ...form, greeting: e.target.value })}
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-600">Project Title</label>
            <input
              type="text"
              value={form.project_title}
              onChange={(e) => setForm({ ...form, project_title: e.target.value })}
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
            />
          </div>
          <div className="sm:col-span-2">
            <label className="mb-1 block text-xs font-medium text-slate-600">
              Project Introduction Paragraph (supports {`{{project_title}}`})
            </label>
            <textarea
              rows={2}
              value={form.intro_paragraph}
              onChange={(e) => setForm({ ...form, intro_paragraph: e.target.value })}
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
            />
          </div>
          <div className="sm:col-span-2">
            <label className="mb-1 block text-xs font-medium text-slate-600">
              Additional Project Description (optional)
            </label>
            <textarea
              rows={2}
              value={form.project_description}
              onChange={(e) => setForm({ ...form, project_description: e.target.value })}
              placeholder="Optional extra project scope paragraph..."
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
            />
          </div>
        </div>
      </section>

      {/* Section 5: Work Description & Amount Table */}
      <section className="rounded-xl border border-slate-200/80 bg-white p-6 shadow-sm">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">
              5. Work Description & Amount Table
            </h2>
            <p className="text-xs text-slate-500">
              Add deliverables below. Total Amount and Indian words update automatically.
            </p>
          </div>
          <button
            onClick={addItem}
            className="inline-flex items-center gap-1 rounded-md bg-brand-50 px-3 py-1.5 text-xs font-medium text-brand-700 hover:bg-brand-100"
          >
            <Plus className="h-3.5 w-3.5" />
            Add Deliverable Row
          </button>
        </div>

        <div className="mt-4 overflow-hidden rounded-lg border border-brand-500/30">
          <table className="w-full text-left text-sm">
            <thead className="bg-brand-700 text-xs font-semibold text-white">
              <tr>
                <th className="w-20 px-3 py-2.5">S.No.</th>
                <th className="px-3 py-2.5">Work Description</th>
                <th className="w-44 px-3 py-2.5 text-right">Amount (INR)</th>
                <th className="w-12 px-2 py-2.5"></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {form.items.map((it, idx) => (
                <tr key={idx}>
                  <td className="px-3 py-2 align-top">
                    <input
                      type="text"
                      value={it.sno}
                      onChange={(e) => updateItem(idx, "sno", e.target.value)}
                      className="w-14 rounded border border-slate-200 px-2 py-1 text-center text-sm"
                    />
                  </td>
                  <td className="px-3 py-2">
                    <textarea
                      rows={2}
                      value={it.description}
                      onChange={(e) => updateItem(idx, "description", e.target.value)}
                      placeholder="Describe deliverable..."
                      className="w-full rounded border border-slate-200 px-2.5 py-1.5 text-sm"
                    />
                  </td>
                  <td className="px-3 py-2 align-top">
                    <input
                      type="text"
                      value={it.amount}
                      onChange={(e) => updateItem(idx, "amount", e.target.value)}
                      className="w-full rounded border border-slate-200 px-2.5 py-1.5 text-right text-sm tabular-nums"
                    />
                  </td>
                  <td className="px-2 py-2 align-top text-center">
                    {form.items.length > 1 && (
                      <button
                        onClick={() => removeItem(idx)}
                        className="rounded p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                        title="Remove row"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    )}
                  </td>
                </tr>
              ))}
              <tr className="bg-[#EAF1F8] font-semibold text-brand-700">
                <td className="px-3 py-2.5"></td>
                <td className="px-3 py-2.5">Total Amount</td>
                <td className="px-3 py-2.5 text-right tabular-nums">₹{calc.total_formatted}</td>
                <td></td>
              </tr>
            </tbody>
          </table>
        </div>

        <div className="mt-3 rounded-lg bg-slate-50 px-4 py-2.5 text-sm italic text-slate-600">
          (Amount in words: {calc.amount_in_words})
        </div>
      </section>

      {/* Section 6: Editable Terms & Conditions + Presets + Live Preview */}
      <section className="rounded-xl border border-slate-200/80 bg-white p-6 shadow-sm space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">
              6. Terms & Conditions (Editable & Reorderable)
            </h2>
            <p className="text-xs text-slate-500">
              Defaults loaded from Harvik_WO_02.pdf. Edit, reorder, add custom paragraphs, or save
              reusable presets without modifying the master PDF.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={resetTermsToDefault}
              className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Default Terms
            </button>
            <button
              type="button"
              onClick={() => addTerm("numbered")}
              className="inline-flex items-center gap-1 rounded-md bg-brand-50 px-3 py-1.5 text-xs font-medium text-brand-700 hover:bg-brand-100"
            >
              <Plus className="h-3.5 w-3.5" />
              Add Condition
            </button>
            <button
              type="button"
              onClick={() => addTerm("paragraph")}
              className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <Plus className="h-3.5 w-3.5" />
              Add Custom Paragraph
            </button>
          </div>
        </div>

        {/* Presets Bar */}
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-slate-50/70 p-3">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-medium text-slate-600">Preset:</span>
            <select
              value={selectedPresetId}
              onChange={(e) => applyPreset(e.target.value)}
              className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-800"
            >
              {presets.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
            {presets.find((p) => p.id === selectedPresetId && !p.is_default) && (
              <button
                type="button"
                onClick={handleDeletePreset}
                className="rounded-md p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                title="Delete selected preset"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            )}
          </div>

          <div className="flex items-center gap-2">
            <input
              type="text"
              value={newPresetName}
              onChange={(e) => setNewPresetName(e.target.value)}
              placeholder="New preset name..."
              className="w-44 rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
            />
            <button
              type="button"
              disabled={!newPresetName.trim() || savingPreset}
              onClick={handleSavePreset}
              className="inline-flex items-center gap-1 rounded-md bg-brand-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-brand-600 disabled:opacity-50"
            >
              <BookmarkPlus className="h-3.5 w-3.5" />
              {savingPreset ? "Saving..." : "Save Preset"}
            </button>
          </div>
        </div>

        {/* Editable Conditions List */}
        <div className="space-y-2.5">
          {form.terms_conditions.length === 0 ? (
            <div className="rounded-lg border border-dashed border-slate-200 p-4 text-center text-xs text-slate-500">
              No conditions added. Click "Add Condition" or "Default Terms" above.
            </div>
          ) : (
            form.terms_conditions.map((t, idx) => {
              const numIndex =
                t.kind === "numbered"
                  ? form.terms_conditions.slice(0, idx + 1).filter((x) => x.kind === "numbered").length
                  : null;
              return (
                <div
                  key={idx}
                  className="flex flex-col gap-2 rounded-lg border border-slate-200 bg-white p-3 sm:flex-row sm:items-start"
                >
                  <div className="flex items-center gap-1.5 pt-1">
                    <span className="w-7 text-center text-xs font-semibold text-slate-500">
                      {numIndex ? `${numIndex}.` : "¶"}
                    </span>
                    <button
                      type="button"
                      onClick={() => moveTerm(idx, -1)}
                      disabled={idx === 0}
                      className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700 disabled:opacity-30"
                      title="Move up"
                    >
                      <ArrowUp className="h-3.5 w-3.5" />
                    </button>
                    <button
                      type="button"
                      onClick={() => moveTerm(idx, 1)}
                      disabled={idx === form.terms_conditions.length - 1}
                      className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700 disabled:opacity-30"
                      title="Move down"
                    >
                      <ArrowDown className="h-3.5 w-3.5" />
                    </button>
                  </div>

                  <div className="grid flex-1 grid-cols-1 gap-2 sm:grid-cols-12">
                    <select
                      value={t.kind}
                      onChange={(e) =>
                        updateTerm(idx, { kind: e.target.value as "numbered" | "paragraph" })
                      }
                      className="rounded-md border border-slate-200 bg-slate-50 px-2 py-1.5 text-xs sm:col-span-2"
                    >
                      <option value="numbered">Numbered</option>
                      <option value="paragraph">Paragraph</option>
                    </select>
                    {t.kind === "numbered" && (
                      <input
                        type="text"
                        placeholder="Bold label (optional, e.g. Warranty:)"
                        value={t.label}
                        onChange={(e) => updateTerm(idx, { label: e.target.value })}
                        className="rounded-md border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-brand-700 sm:col-span-3"
                      />
                    )}
                    <textarea
                      rows={1}
                      placeholder={
                        t.kind === "paragraph"
                          ? "Enter custom paragraph text..."
                          : "Enter condition details..."
                      }
                      value={t.text}
                      onChange={(e) => updateTerm(idx, { text: e.target.value })}
                      className={`rounded-md border border-slate-200 px-2.5 py-1.5 text-xs ${
                        t.kind === "numbered" ? "sm:col-span-7" : "sm:col-span-10"
                      }`}
                    />
                  </div>

                  <button
                    type="button"
                    onClick={() => removeTerm(idx)}
                    className="self-end rounded p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600 sm:self-start"
                    title="Remove condition"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              );
            })
          )}
        </div>

        {/* Live PDF Style Preview of Terms & Conditions */}
        {form.terms_conditions.length > 0 && (
          <div className="rounded-lg border border-slate-200 bg-white p-5">
            <div className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
              Live PDF Section Preview
            </div>
            <div className="mt-2 font-sans text-[13.5px]">
              <div className="font-bold text-[#1A3A5C]">Terms &amp; Conditions:</div>
              <div className="mt-1 h-[1px] w-full bg-[#2462A6]" />
              <div className="mt-3 space-y-1.5 text-slate-900">
                {(() => {
                  let n = 0;
                  return form.terms_conditions.map((t, i) => {
                    if (!t.label.trim() && !t.text.trim()) return null;
                    if (t.kind === "paragraph") {
                      return (
                        <p key={i} className="leading-snug">
                          {t.label ? `${t.label} ${t.text}` : t.text}
                        </p>
                      );
                    }
                    n += 1;
                    return (
                      <div key={i} className="flex gap-2 pl-4 leading-snug">
                        <span className="w-4 shrink-0">{n}.</span>
                        <div>
                          {t.label && <span className="font-bold text-[#1A3A5C]">{t.label} </span>}
                          <span>{t.text}</span>
                        </div>
                      </div>
                    );
                  });
                })()}
              </div>
            </div>
          </div>
        )}
      </section>

      {/* Section 7: Final Document Output */}
      {generatedDoc && (
        <section className="rounded-xl border border-emerald-200 bg-emerald-50/40 p-6 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="flex items-center gap-3">
              <CheckCircle2 className="h-6 w-6 text-emerald-600" />
              <div>
                <h3 className="text-sm font-semibold text-slate-900">
                  Work Order PDF Ready: {generatedDoc.filename_base}.pdf
                </h3>
                <p className="text-xs text-slate-600">
                  {generatedDoc.organization_name} • ₹{generatedDoc.total_formatted} (
                  {generatedDoc.amount_in_words}) • {generatedDoc.page_count} page(s)
                </p>
              </div>
            </div>
            <div className="flex items-center gap-2">
              <StatusBadge status={generatedDoc.status} />
              <button
                onClick={async () => {
                  const res = await api.workOrders.previewDocument(generatedDoc.id);
                  setPreviewModal({
                    title: `${generatedDoc.filename_base}.pdf`,
                    subtitle: `${generatedDoc.organization_name} • ₹${generatedDoc.total_formatted}`,
                    pages: res.pages,
                    referencePages: [],
                  });
                }}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                <Eye className="h-3.5 w-3.5" />
                Preview PDF
              </button>
              <a
                href={api.workOrders.downloadUrl(generatedDoc.id)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-brand-700 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-brand-600"
              >
                <Download className="h-3.5 w-3.5" />
                Download PDF
              </a>
            </div>
          </div>
        </section>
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
