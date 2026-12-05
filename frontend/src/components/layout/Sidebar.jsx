import { NavLink } from "react-router-dom";
import {
  BrainCircuit,
  ChevronLeft,
  ChevronRight,
  Compass,
  FileText,
  GitBranch,
  LayoutDashboard,
  Lightbulb,
  MessageSquareText,
  Settings,
  X,
} from "lucide-react";

export const NAV_ITEMS = [
  { to: "/", label: "Overview", icon: LayoutDashboard, end: true },
  { to: "/chat", label: "Knowledge Chat", icon: MessageSquareText },
  { to: "/documents", label: "Documents", icon: FileText },
  { to: "/memory", label: "Organizational Memory", icon: BrainCircuit },
  { to: "/graph", label: "Knowledge Graph", icon: GitBranch },
  { to: "/discovery", label: "Forgotten Knowledge", icon: Compass },
  { to: "/decisions", label: "Decisions & Insights", icon: Lightbulb },
  { to: "/settings", label: "Settings", icon: Settings },
];

function EchoBrand({ collapsed }) {
  return (
    <div className="flex items-center gap-3 px-1">
      <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-indigo-500/30 bg-indigo-500/15 text-indigo-300">
        <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2">
          <circle cx="12" cy="12" r="9" />
          <path d="M9 8h6M9 12h5M9 16h6M9 8v8" strokeLinecap="round" />
        </svg>
      </div>
      {!collapsed && (
        <div className="min-w-0">
          <p className="truncate text-sm font-semibold tracking-tight text-slate-100">
            Project Echo
          </p>
          <p className="truncate text-[11px] text-slate-400">
            Organizational Memory
          </p>
        </div>
      )}
    </div>
  );
}

export default function Sidebar({ collapsed, onToggleCollapse, mobileOpen, onCloseMobile }) {
  const navContent = (isMobile = false) => (
    <div className="flex h-full flex-col border-r border-slate-800/90 bg-echo-surface">
      <div className="flex h-16 items-center justify-between border-b border-slate-800/80 px-4">
        <EchoBrand collapsed={!isMobile && collapsed} />
        {isMobile ? (
          <button
            type="button"
            onClick={onCloseMobile}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-slate-200"
            aria-label="Close navigation"
          >
            <X className="h-4 w-4" />
          </button>
        ) : (
          <button
            type="button"
            onClick={onToggleCollapse}
            className="hidden rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-slate-200 lg:inline-flex"
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? (
              <ChevronRight className="h-4 w-4" />
            ) : (
              <ChevronLeft className="h-4 w-4" />
            )}
          </button>
        )}
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
        {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            onClick={() => isMobile && onCloseMobile()}
            title={!isMobile && collapsed ? label : undefined}
            className={({ isActive }) =>
              `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition ${
                isActive
                  ? "border border-indigo-500/30 bg-indigo-500/15 text-indigo-200"
                  : "border border-transparent text-slate-400 hover:bg-slate-800/60 hover:text-slate-200"
              }`
            }
          >
            <Icon className="h-4 w-4 shrink-0" />
            {(isMobile || !collapsed) && <span className="truncate">{label}</span>}
          </NavLink>
        ))}
      </nav>

      {(!collapsed || isMobile) && (
        <div className="border-t border-slate-800/80 p-3">
          <div className="rounded-lg border border-slate-800 bg-slate-900/70 px-3 py-2.5">
            <p className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
              LLM Engine
            </p>
            <p className="mt-0.5 text-xs font-medium text-indigo-300">
              Adaption Centralized RAG
            </p>
          </div>
        </div>
      )}
    </div>
  );

  return (
    <>
      <aside
        className={`hidden shrink-0 transition-all duration-200 lg:block ${
          collapsed ? "w-[74px]" : "w-64"
        }`}
      >
        <div className="sticky top-0 h-screen">{navContent(false)}</div>
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-black/60"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <div className="relative z-10 h-full w-64">{navContent(true)}</div>
        </div>
      )}
    </>
  );
}
