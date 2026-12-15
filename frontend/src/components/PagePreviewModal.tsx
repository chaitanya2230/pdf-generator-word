import React, { useState } from "react";
import { Columns, FileCheck2, X } from "lucide-react";
import type { PreviewPageImage } from "../types";

interface Props {
  title: string;
  subtitle?: string;
  pages: PreviewPageImage[];
  referencePages?: PreviewPageImage[];
  onClose: () => void;
}

export const PagePreviewModal: React.FC<Props> = ({
  title,
  subtitle,
  pages,
  referencePages = [],
  onClose,
}) => {
  const [compareMode, setCompareMode] = useState(referencePages.length > 0);
  const [activePage, setActivePage] = useState(1);

  const currentGenerated = pages.find((p) => p.page === activePage) || pages[0];
  const currentReference = referencePages.find((p) => p.page === activePage) || referencePages[0];

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-4 backdrop-blur-sm">
      <div className="flex max-h-[92vh] w-full max-w-6xl flex-col overflow-hidden rounded-xl border border-slate-200 bg-white shadow-2xl">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand-50 text-brand-600">
              <FileCheck2 className="h-5 w-5" />
            </div>
            <div>
              <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
              {subtitle && <p className="text-xs text-slate-500">{subtitle}</p>}
            </div>
          </div>

          <div className="flex items-center gap-2">
            {/* Page selector */}
            <div className="flex items-center gap-1 rounded-lg border border-slate-200 bg-slate-50 p-1">
              {pages.map((p) => (
                <button
                  key={p.page}
                  onClick={() => setActivePage(p.page)}
                  className={`rounded-md px-2.5 py-1 text-xs font-medium transition ${
                    activePage === p.page
                      ? "bg-white text-brand-700 shadow-sm"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  Page {p.page}
                </button>
              ))}
            </div>

            {referencePages.length > 0 && (
              <button
                onClick={() => setCompareMode((v) => !v)}
                className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
                  compareMode
                    ? "border-brand-500 bg-brand-50 text-brand-700"
                    : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                }`}
              >
                <Columns className="h-3.5 w-3.5" />
                {compareMode ? "Side-by-Side Comparison" : "Compare vs Reference"}
              </button>
            )}

            <button
              onClick={onClose}
              className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
            >
              <X className="h-5 w-5" />
            </button>
          </div>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto bg-slate-100 p-6">
          <div
            className={`mx-auto grid gap-6 ${
              compareMode && currentReference ? "max-w-5xl grid-cols-1 lg:grid-cols-2" : "max-w-2xl grid-cols-1"
            }`}
          >
            {currentGenerated && (
              <div className="flex flex-col">
                <div className="mb-2 flex items-center justify-between text-xs font-medium text-slate-600">
                  <span>Generated Document — Page {currentGenerated.page}</span>
                  <span>
                    {pages.length} {pages.length === 1 ? "page" : "pages"}
                  </span>
                </div>
                <div className="overflow-hidden rounded-lg border border-slate-200 bg-white shadow-sm">
                  <img
                    src={currentGenerated.data_url}
                    alt={`Generated page ${currentGenerated.page}`}
                    className="w-full h-auto block"
                  />
                </div>
              </div>
            )}

            {compareMode && currentReference && (
              <div className="flex flex-col">
                <div className="mb-2 flex items-center justify-between text-xs font-medium text-slate-600">
                  <span>Original Reference (NK_INTERNSHIP.pdf) — Page {currentReference.page}</span>
                  <span>Design & Content Baseline</span>
                </div>
                <div className="overflow-hidden rounded-lg border border-slate-200 bg-white shadow-sm">
                  <img
                    src={currentReference.data_url}
                    alt={`Reference page ${currentReference.page}`}
                    className="w-full h-auto block"
                  />
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
