import { useEffect, useState } from "react";
import { useLocation } from "react-router-dom";
import Sidebar from "./Sidebar";
import Topbar from "./Topbar";

export default function AppLayout({ pageTitle, children }) {
  const { pathname } = useLocation();
  const isConversation = pathname === "/chat";
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    if (!mobileOpen) return;
    const closeOnEscape = (event) => {
      if (event.key === "Escape") setMobileOpen(false);
    };
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [mobileOpen]);

  return (
    <div className={`echo-shell ${isConversation ? "echo-shell-conversation" : ""}`}>
      <Sidebar pathname={pathname} collapsed={collapsed} mobileOpen={mobileOpen}
        onToggleCollapse={() => setCollapsed((previous) => !previous)}
        onCloseMobile={() => setMobileOpen(false)} />
      <div className="echo-shell-main">
        <Topbar pageTitle={pageTitle} onOpenMobileMenu={() => setMobileOpen(true)} />
        <main className={isConversation ? "echo-conversation-main" : "echo-main"}>
          {pathname !== "/" && <h1 className="sr-only">{pageTitle}</h1>}
          {children}
        </main>
      </div>
    </div>
  );
}
