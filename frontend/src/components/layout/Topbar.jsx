import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Bell, Check, ChevronDown, ChevronRight, Command, Menu, Search, User } from "lucide-react";
import { toast } from "sonner";
import { useScope } from "../../context/ScopeContext";

export default function Topbar({ pageTitle, onOpenMobileMenu }) {
  const navigate = useNavigate();
  const {
    organizationId, projectId, principalId, updateScope, globalSearch, setGlobalSearch,
    notifications, notificationsLoading, markAsRead,
  } = useScope();
  const [panel, setPanel] = useState(null);
  const [draftScope, setDraftScope] = useState({ organizationId, projectId });
  const searchRef = useRef(null);
  const headerRef = useRef(null);
  const unreadCount = notifications.filter((notice) => !notice.read).length;

  useEffect(() => {
    const handleKey = (event) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setPanel("search");
        searchRef.current?.focus();
      }
      if (event.key === "Escape") setPanel(null);
    };
    const handleOutside = (event) => {
      if (!headerRef.current?.contains(event.target)) setPanel(null);
    };
    window.addEventListener("keydown", handleKey);
    window.addEventListener("pointerdown", handleOutside);
    return () => {
      window.removeEventListener("keydown", handleKey);
      window.removeEventListener("pointerdown", handleOutside);
    };
  }, []);

  useEffect(() => {
    if (panel === "search") searchRef.current?.focus();
  }, [panel]);

  function togglePanel(next) {
    if (next === "profile") setDraftScope({ organizationId, projectId });
    setPanel((current) => current === next ? null : next);
  }

  function submitSearch(event) {
    event.preventDefault();
    if (!globalSearch.trim()) return;
    setPanel(null);
    navigate("/memory");
  }

  async function handleMarkRead(id) {
    try {
      await markAsRead(id);
    } catch {
      toast.error("Could not update notification status");
    }
  }

  return (
    <header className="echo-topbar" ref={headerRef}>
      <div className="echo-breadcrumb">
        <button type="button" className="echo-icon-button echo-mobile-only" onClick={onOpenMobileMenu} aria-label="Open navigation">
          <Menu size={19} />
        </button>
        <Link to="/">Workspace</Link>
        <ChevronRight size={13} />
        <span>{pageTitle}</span>
      </div>

      <div className="echo-topbar-actions">
        <form className={`echo-search ${panel === "search" ? "is-open" : ""}`} role="search" onSubmit={submitSearch}>
          <Search size={16} aria-hidden="true" />
          <input ref={searchRef} aria-label="Search workspace" value={globalSearch} type="search"
            placeholder="Search workspace..." onChange={(event) => setGlobalSearch(event.target.value)} />
          <kbd aria-hidden="true"><Command size={12} /> K</kbd>
        </form>
        <button type="button" className="echo-icon-button echo-mobile-only" onClick={() => togglePanel("search")}
          aria-label="Search workspace" aria-expanded={panel === "search"}><Search size={18} /></button>
        <div className="echo-topbar-popover-anchor">
          <button type="button" className="echo-icon-button echo-bell" onClick={() => togglePanel("notifications")}
            aria-label={unreadCount ? `Notifications, ${unreadCount} unread` : "Notifications"} aria-expanded={panel === "notifications"}>
            <Bell size={19} strokeWidth={1.7} />
            {unreadCount > 0 && <i />}
          </button>
          {panel === "notifications" && (
            <div className="echo-popover">
              <div className="echo-popover-title">
                <strong>Discovery notifications</strong>
                <Link to="/discovery" onClick={() => setPanel(null)}>Open Discovery</Link>
              </div>
              <ul className="echo-alert-list">
                {notifications.map((notice) => (
                  <li key={notice.id}>
                    <p>{notice.historical_issue || notice.explanation}</p>
                    {!notice.read && <button type="button" onClick={() => handleMarkRead(notice.id)}><Check size={14} /> Mark read</button>}
                  </li>
                ))}
              </ul>
              {!notifications.length && <p className="echo-popover-empty">{notificationsLoading ? "Loading notifications…" : "No discovery notifications for this workspace."}</p>}
            </div>
          )}
        </div>
        <div className="echo-topbar-popover-anchor">
          <button type="button" className="echo-profile" aria-label="User profile and workspace scope"
            aria-expanded={panel === "profile"} onClick={() => togglePanel("profile")}>
            <span><User size={16} /></span><ChevronDown size={13} />
          </button>
          {panel === "profile" && (
            <div className="echo-popover">
              <div className="echo-popover-title">
                <strong title={principalId}>{principalId}</strong>
                <Link to="/settings" onClick={() => setPanel(null)}>Settings</Link>
              </div>
              <form className="echo-scope-form" onSubmit={(event) => {
                event.preventDefault();
                updateScope(draftScope);
                setPanel(null);
              }}>
                <label>Organization ID<input className="echo-input" value={draftScope.organizationId}
                  pattern="[A-Za-z0-9_\-]+" maxLength={64} required
                  onChange={(event) => setDraftScope({ ...draftScope, organizationId: event.target.value })} /></label>
                <label>Project ID<input className="echo-input" value={draftScope.projectId}
                  pattern="[A-Za-z0-9_\-]+" maxLength={64} required
                  onChange={(event) => setDraftScope({ ...draftScope, projectId: event.target.value })} /></label>
                <button type="submit" className="echo-btn-primary">Apply workspace</button>
              </form>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
