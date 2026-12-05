import { lazy, Suspense } from "react";
import { BrowserRouter, NavLink, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { Toaster } from "sonner";
import { ScopeProvider } from "./context/ScopeContext";
import AppLayout from "./components/layout/AppLayout";
import Dashboard from "./pages/Dashboard";
import { LoadingState } from "./components/common/StateViews";

const Analytics = lazy(() => import("./pages/Analytics"));
const KnowledgeChat = lazy(() => import("./pages/KnowledgeChat"));
const Documents = lazy(() => import("./pages/Documents"));
const OrganizationalMemory = lazy(() => import("./pages/OrganizationalMemory"));
const KnowledgeGraph = lazy(() => import("./pages/KnowledgeGraph"));
const Discovery = lazy(() => import("./pages/Discovery"));
const Decisions = lazy(() => import("./pages/Decisions"));
const Settings = lazy(() => import("./pages/Settings"));

const ROUTE_TITLES = {
  "/": "Overview",
  "/chat": "AI Conversations",
  "/documents": "Knowledge Vault",
  "/memory": "Organizational Memory",
  "/graph": "Organizational Knowledge Graph",
  "/discovery": "Forgotten Knowledge Discovery",
  "/issues": "Issue Tracker",
  "/decisions": "Decisions & Insights",
  "/analytics": "Analytics",
  "/settings": "Settings",
};

const SECTION_LINKS = [
  [["/documents", "Documents"], ["/memory", "Organizational Memory"]],
  [["/issues", "Issues"], ["/decisions", "Decisions & Insights"]],
];

function RoutedWorkspace() {
  const { pathname } = useLocation();
  const pageTitle = ROUTE_TITLES[pathname] || "Project ECHO";
  const links = SECTION_LINKS.find((section) => section.some(([path]) => path === pathname));

  return (
    <AppLayout pageTitle={pageTitle}>
      {links && (
        <nav className="mb-5 flex flex-wrap gap-2" aria-label={links[0][1] === "Issues" ? "Issue tracker views" : "Knowledge vault views"}>
          {links.map(([path, label]) => (
            <NavLink key={path} to={path} end
              className={({ isActive }) => `echo-btn-secondary ${isActive ? "!border-[#BCD0E2] !bg-echo-pale" : ""}`}>
              {label}
            </NavLink>
          ))}
        </nav>
      )}
      <Suspense fallback={<LoadingState label="Loading page…" />}>
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/chat" element={<KnowledgeChat />} />
          <Route path="/documents" element={<Documents />} />
          <Route path="/memory" element={<OrganizationalMemory key="memory" />} />
          <Route path="/graph" element={<KnowledgeGraph />} />
          <Route path="/discovery" element={<Discovery />} />
          <Route path="/issues" element={<OrganizationalMemory key="issues" issuesOnly />} />
          <Route path="/decisions" element={<Decisions />} />
          <Route path="/analytics" element={<Analytics />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Suspense>
    </AppLayout>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <ScopeProvider>
        <RoutedWorkspace />
        <Toaster theme="light" position="bottom-right" richColors />
      </ScopeProvider>
    </BrowserRouter>
  );
}
