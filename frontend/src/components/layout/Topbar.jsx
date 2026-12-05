import { useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Bell,
  Building2,
  Check,
  Menu,
  Search,
  User,
} from "lucide-react";
import { useScope } from "../../context/ScopeContext";
import { toast } from "sonner";

export default function Topbar({ pageTitle, onOpenMobileMenu }) {
  const navigate = useNavigate();
  const {
    organizationId,
    projectId,
    principalId,
    updateScope,
    globalSearch,
    setGlobalSearch,
    notifications,
    markAsRead,
  } = useScope();

  const [scopeOpen, setScopeOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [draftOrg, setDraftOrg] = useState(organizationId);
  const [draftProject, setDraftProject] = useState(projectId);

  const unreadCount = notifications.filter((n) => !n.read).length;

  const handleGlobalSearchSubmit = (e) => {
    e.preventDefault();
    if (!globalSearch.trim()) return;
    navigate("/memory");
  };

  const handleSaveScope = (e) => {
    e.preventDefault();
    updateScope({ organizationId: draftOrg, projectId: draftProject });
    setScopeOpen(false);
    toast.success(`Switched workspace to ${draftOrg} / ${draftProject}`);
  };

  const handleMarkRead = async (id) => {
    try {
      await markAsRead(id);
      toast.success("Notification marked as read");
    } catch {
      toast.error("Could not update notification status");
    }
  };

  return (
    <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-4 border-b border-slate-800/90 bg-echo-surface/95 px-4 backdrop-blur-sm sm:px-6">
      <div className="flex min-w-0 items-center gap-3">
        <button
          type="button"
          onClick={onOpenMobileMenu}
          className="rounded-lg p-2 text-slate-400 hover:bg-slate-800 hover:text-slate-200 lg:hidden"
          aria-label="Open menu"
        >
          <Menu className="h-5 w-5" />
        </button>
        <h1 className="truncate text-base font-semibold text-slate-100 sm:text-lg">
          {pageTitle}
        </h1>
      </div>

      <form
        onSubmit={handleGlobalSearchSubmit}
        className="hidden max-w-md flex-1 md:block"
      >
        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
          <input
            type="search"
            value={globalSearch}
            onChange={(e) => setGlobalSearch(e.target.value)}
            placeholder="Search organizational memory, decisions, docs..."
            className="echo-input pl-9 pr-3 py-1.5 text-xs"
          />
        </div>
      </form>

      <div className="flex items-center gap-2 sm:gap-3">
        {/* Org / Project Selector */}
        <div className="relative">
          <button
            type="button"
            onClick={() => {
              setDraftOrg(organizationId);
              setDraftProject(projectId);
              setScopeOpen((prev) => !prev);
              setNotifOpen(false);
            }}
            className="flex items-center gap-2 rounded-lg border border-slate-700/80 bg-slate-900/90 px-2.5 py-1.5 text-xs text-slate-200 hover:border-slate-600"
          >
            <Building2 className="h-3.5 w-3.5 text-indigo-400" />
            <span className="hidden max-w-[140px] truncate sm:inline">
              {organizationId} / {projectId}
            </span>
          </button>

          {scopeOpen && (
            <form
              onSubmit={handleSaveScope}
              className="absolute right-0 mt-2 w-72 rounded-xl border border-slate-700 bg-echo-surface p-4 shadow-xl"
            >
              <p className="text-xs font-semibold text-slate-200">
                Active Workspace Scope
              </p>
              <div className="mt-3 space-y-2.5">
                <div>
                  <label className="mb-1 block text-[11px] text-slate-400">
                    Organization ID
                  </label>
                  <input
                    className="echo-input py-1.5 text-xs"
                    value={draftOrg}
                    onChange={(e) => setDraftOrg(e.target.value)}
                    pattern="^[A-Za-z0-9_-]+$"
                    required
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[11px] text-slate-400">
                    Project ID
                  </label>
                  <input
                    className="echo-input py-1.5 text-xs"
                    value={draftProject}
                    onChange={(e) => setDraftProject(e.target.value)}
                    pattern="^[A-Za-z0-9_-]+$"
                    required
                  />
                </div>
              </div>
              <div className="mt-3 flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setScopeOpen(false)}
                  className="echo-btn-secondary px-3 py-1 text-xs"
                >
                  Cancel
                </button>
                <button type="submit" className="echo-btn-primary px-3 py-1 text-xs">
                  Apply
                </button>
              </div>
            </form>
          )}
        </div>

        {/* Discovery Notifications */}
        <div className="relative">
          <button
            type="button"
            onClick={() => {
              setNotifOpen((prev) => !prev);
              setScopeOpen(false);
            }}
            className="relative rounded-lg border border-slate-800 bg-slate-900/90 p-2 text-slate-300 hover:border-slate-700 hover:text-white"
            aria-label="Discovery notifications"
          >
            <Bell className="h-4 w-4" />
            {unreadCount > 0 && (
              <span className="absolute -right-1 -top-1 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-indigo-500 px-1 text-[10px] font-semibold text-white">
                {unreadCount}
              </span>
            )}
          </button>

          {notifOpen && (
            <div className="absolute right-0 mt-2 w-80 rounded-xl border border-slate-700 bg-echo-surface p-3 shadow-xl">
              <div className="flex items-center justify-between border-b border-slate-800 pb-2">
                <p className="text-xs font-semibold text-slate-200">
                  Discovery Notifications
                </p>
                <button
                  type="button"
                  onClick={() => {
                    setNotifOpen(false);
                    navigate("/discovery");
                  }}
                  className="text-[11px] text-indigo-400 hover:text-indigo-300"
                >
                  Open Discovery
                </button>
              </div>
              <div className="mt-2 max-h-64 space-y-2 overflow-y-auto">
                {notifications.length === 0 ? (
                  <p className="py-4 text-center text-xs text-slate-400">
                    No discovery notifications for this scope.
                  </p>
                ) : (
                  notifications.map((notice) => (
                    <div
                      key={notice.id}
                      className={`rounded-lg border p-2.5 text-xs ${
                        notice.read
                          ? "border-slate-800 bg-slate-900/40 text-slate-400"
                          : "border-indigo-500/30 bg-indigo-500/10 text-slate-200"
                      }`}
                    >
                      <p className="line-clamp-2 font-medium">{notice.explanation}</p>
                      <div className="mt-1.5 flex items-center justify-between">
                        <span className="text-[10px] text-slate-400">
                          {notice.kind}
                        </span>
                        {!notice.read && (
                          <button
                            type="button"
                            onClick={() => handleMarkRead(notice.id)}
                            className="inline-flex items-center gap-1 text-[11px] text-indigo-300 hover:text-indigo-200"
                          >
                            <Check className="h-3 w-3" />
                            Mark read
                          </button>
                        )}
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>
          )}
        </div>

        {/* User Profile */}
        <button
          type="button"
          onClick={() => navigate("/settings")}
          className="flex items-center gap-2 rounded-lg border border-slate-800 bg-slate-900/90 px-2.5 py-1.5 text-xs text-slate-300 hover:border-slate-700"
          title={`Principal: ${principalId}`}
        >
          <div className="flex h-5 w-5 items-center justify-center rounded-full bg-indigo-500/20 text-indigo-300">
            <User className="h-3 w-3" />
          </div>
          <span className="hidden max-w-[110px] truncate sm:inline">
            {principalId}
          </span>
        </button>
      </div>
    </header>
  );
}
