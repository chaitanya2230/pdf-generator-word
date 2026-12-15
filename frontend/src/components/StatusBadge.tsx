import React from "react";

const STYLES: Record<string, string> = {
  completed: "bg-emerald-50 text-emerald-700 border-emerald-200",
  running: "bg-blue-50 text-blue-700 border-blue-200",
  queued: "bg-slate-100 text-slate-700 border-slate-200",
  pending: "bg-amber-50 text-amber-700 border-amber-200",
  partial: "bg-amber-50 text-amber-800 border-amber-200",
  failed: "bg-rose-50 text-rose-700 border-rose-200",
};

export const StatusBadge: React.FC<{ status: string }> = ({ status }) => {
  const key = status.toLowerCase();
  const cls = STYLES[key] ?? "bg-slate-100 text-slate-700 border-slate-200";
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium capitalize ${cls}`}
    >
      <span
        className={`h-1.5 w-1.5 rounded-full ${
          key === "completed"
            ? "bg-emerald-500"
            : key === "running"
            ? "bg-blue-500 animate-pulse"
            : key === "failed"
            ? "bg-rose-500"
            : "bg-amber-500"
        }`}
      />
      {status}
    </span>
  );
};
