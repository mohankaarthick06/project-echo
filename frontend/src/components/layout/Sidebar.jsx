import { NavLink } from "react-router-dom";
import {
  Archive, ChartNoAxesCombined, ChevronDown, CircleAlert, Compass, LayoutDashboard,
  MessageSquareText, Network, PanelLeftClose, PanelLeftOpen, Settings, X,
} from "lucide-react";

export const NAV_ITEMS = [
  { to: "/", label: "Overview", icon: LayoutDashboard, end: true },
  { to: "/chat", label: "AI Conversations", icon: MessageSquareText },
  { to: "/documents", label: "Knowledge Vault", icon: Archive, aliases: ["/memory"] },
  { to: "/graph", label: "Knowledge Graph", icon: Network },
  { to: "/discovery", label: "Forgotten Knowledge Discovery", icon: Compass },
  { to: "/issues", label: "Issue Tracker", icon: CircleAlert, aliases: ["/decisions"] },
  { to: "/analytics", label: "Analytics", icon: ChartNoAxesCombined },
  { to: "/settings", label: "Settings", icon: Settings },
];

export default function Sidebar({ collapsed, pathname, onToggleCollapse, mobileOpen, onCloseMobile }) {
  const renderContent = (mobile = false) => {
    const compact = collapsed && !mobile;
    const ToggleIcon = mobile ? X : compact ? PanelLeftOpen : PanelLeftClose;

    return (
      <div className={`echo-sidebar-inner ${compact ? "is-compact" : ""}`}>
        <div className="echo-brand">
          <NavLink to="/" onClick={onCloseMobile} aria-label="Project ECHO overview" className="echo-brand-link">
            <span className="echo-brand-mark" aria-hidden="true"><i /><i /><i /></span>
            {!compact && <span>Project <strong>ECHO</strong></span>}
          </NavLink>
          <button type="button" className="echo-icon-button echo-sidebar-toggle"
            onClick={mobile ? onCloseMobile : onToggleCollapse}
            aria-label={mobile ? "Close navigation" : compact ? "Expand sidebar" : "Collapse sidebar"}>
            <ToggleIcon size={17} />
          </button>
        </div>

        <div className="echo-sidebar-menu">
          {!compact && <p className="echo-sidebar-label">Workspace</p>}
          <nav aria-label="Workspace navigation">
            {NAV_ITEMS.map(({ to, label, icon: Icon, end, aliases }) => (
              <NavLink key={to} to={to} end={end} onClick={onCloseMobile}
                title={compact ? label : undefined} aria-label={label}
                className={({ isActive }) => `echo-nav-link ${isActive || aliases?.includes(pathname) ? "is-active" : ""}`}>
                <Icon size={17} strokeWidth={1.7} />
                {!compact && <span>{label}</span>}
              </NavLink>
            ))}
          </nav>
        </div>

        <NavLink to="/settings" className="echo-sidebar-footer" onClick={onCloseMobile} aria-label="Workspace settings">
          <span className="echo-workspace-mark">E</span>
          {!compact && <><span className="echo-sidebar-account"><strong>Project ECHO</strong><small>Workspace settings</small></span><ChevronDown size={14} /></>}
        </NavLink>
      </div>
    );
  };

  return (
    <>
      <aside className={`echo-sidebar ${collapsed ? "is-collapsed" : ""}`}>{renderContent()}</aside>
      {mobileOpen && (
        <div className="echo-sidebar-overlay">
          <button type="button" aria-label="Dismiss navigation" onClick={onCloseMobile} />
          <aside className="echo-sidebar-drawer">{renderContent(true)}</aside>
        </div>
      )}
    </>
  );
}
