import React from "react";
import {
  Briefcase,
  FilePlus2,
  Files,
  FolderKanban,
  History,
  LayoutDashboard,
  Layers,
  Settings,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import type { HealthInfo, NavPage } from "../types";

interface LayoutProps {
  activePage: NavPage;
  onNavigate: (page: NavPage) => void;
  health: HealthInfo | null;
  children: React.ReactNode;
}

const INTERNSHIP_NAV: { id: NavPage; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { id: "create", label: "Create Offer Letter", icon: FilePlus2 },
  { id: "templates", label: "Template Library", icon: Layers },
  { id: "bulk", label: "Bulk Generation", icon: FolderKanban },
  { id: "documents", label: "Generated Documents", icon: Files },
  { id: "history", label: "Generation History", icon: History },
];

const WORK_ORDER_NAV: { id: NavPage; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { id: "wo-create", label: "Create Work Order", icon: Briefcase },
  { id: "wo-bulk", label: "Bulk Work Orders", icon: FolderKanban },
  { id: "wo-history", label: "Work Order History", icon: History },
];

export const Layout: React.FC<LayoutProps> = ({ activePage, onNavigate, health, children }) => {
  const engineReady = health ? health.engines.libreoffice || health.engines.word_com : false;
  const engineName = health?.engines.libreoffice
    ? "LibreOffice Headless"
    : health?.engines.word_com
    ? "Microsoft Word Engine"
    : "No PDF Engine";

  return (
    <div className="flex min-h-screen bg-[#F8FAFC] text-slate-900">
      {/* Sidebar */}
      <aside className="fixed inset-y-0 left-0 z-30 flex w-64 flex-col border-r border-slate-200/80 bg-white">
        <div className="flex h-16 items-center gap-3 border-b border-slate-100 px-5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand-700 text-white shadow-sm">
            <Sparkles className="h-4.5 w-4.5" />
          </div>
          <div>
            <div className="text-sm font-semibold tracking-tight text-slate-900">SmartDoc</div>
            <div className="text-[11px] font-medium text-slate-500">Bulk PDF Generator</div>
          </div>
        </div>

        <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-5">
          <div>
            <button
              onClick={() => onNavigate("dashboard")}
              className={`flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left text-[13.5px] font-medium transition ${
                activePage === "dashboard"
                  ? "bg-brand-50 text-brand-700"
                  : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
              }`}
            >
              <LayoutDashboard
                className={`h-4 w-4 ${activePage === "dashboard" ? "text-brand-600" : "text-slate-400"}`}
              />
              Dashboard
            </button>
          </div>

          <div className="space-y-1">
            <div className="px-3 pb-1 text-[10.5px] font-semibold uppercase tracking-wider text-slate-400">
              Internship Offer Letter
            </div>
            {INTERNSHIP_NAV.map((item) => {
              const Icon = item.icon;
              const active = activePage === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => onNavigate(item.id)}
                  className={`flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left text-[13.5px] font-medium transition ${
                    active
                      ? "bg-brand-50 text-brand-700"
                      : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
                  }`}
                >
                  <Icon className={`h-4 w-4 ${active ? "text-brand-600" : "text-slate-400"}`} />
                  {item.label}
                </button>
              );
            })}
          </div>

          <div className="space-y-1">
            <div className="px-3 pb-1 text-[10.5px] font-semibold uppercase tracking-wider text-slate-400">
              Work Order Generator
            </div>
            {WORK_ORDER_NAV.map((item) => {
              const Icon = item.icon;
              const active = activePage === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => onNavigate(item.id)}
                  className={`flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left text-[13.5px] font-medium transition ${
                    active
                      ? "bg-brand-50 text-brand-700"
                      : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
                  }`}
                >
                  <Icon className={`h-4 w-4 ${active ? "text-brand-600" : "text-slate-400"}`} />
                  {item.label}
                </button>
              );
            })}
          </div>

          <div className="pt-1">
            <button
              onClick={() => onNavigate("settings")}
              className={`flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left text-[13.5px] font-medium transition ${
                activePage === "settings"
                  ? "bg-brand-50 text-brand-700"
                  : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
              }`}
            >
              <Settings
                className={`h-4 w-4 ${activePage === "settings" ? "text-brand-600" : "text-slate-400"}`}
              />
              Settings
            </button>
          </div>
        </nav>

        {/* System Status Footer */}
        <div className="border-t border-slate-100 p-4 space-y-2">
          <div className="flex items-center justify-between text-xs">
            <span className="text-slate-500">PDF Engine</span>
            <span className={`font-medium ${engineReady ? "text-emerald-600" : "text-rose-600"}`}>
              {engineName}
            </span>
          </div>
          <div className="flex items-center justify-between text-xs">
            <span className="text-slate-500">Brand Assets</span>
            <span
              className={`inline-flex items-center gap-1 font-medium ${
                health?.brand_assets_ok ? "text-emerald-600" : "text-rose-600"
              }`}
            >
              <ShieldCheck className="h-3.5 w-3.5" />
              {health?.brand_assets_ok ? "4/4 Verified" : "Missing Asset"}
            </span>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <main className="ml-64 flex-1 min-w-0">
        {health && !health.brand_assets_ok && (
          <div className="border-b border-rose-200 bg-rose-50 px-8 py-2.5 text-xs font-medium text-rose-800">
            Warning: One or more official company brand assets in{" "}
            <code className="rounded bg-rose-100 px-1 py-0.5">SmartDoc/assets/</code> are missing.
            Check Settings to inspect asset status.
          </div>
        )}
        <div className="mx-auto max-w-7xl px-8 py-7">{children}</div>
      </main>
    </div>
  );
};
