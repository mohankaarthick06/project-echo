import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { Toaster } from "sonner";
import { ScopeProvider } from "./context/ScopeContext";
import AppLayout from "./components/layout/AppLayout";
import Dashboard from "./pages/Dashboard";
import KnowledgeChat from "./pages/KnowledgeChat";
import Documents from "./pages/Documents";
import OrganizationalMemory from "./pages/OrganizationalMemory";
import KnowledgeGraph from "./pages/KnowledgeGraph";
import Discovery from "./pages/Discovery";
import Decisions from "./pages/Decisions";
import Settings from "./pages/Settings";

const ROUTE_TITLES = {
  "/": "Overview",
  "/chat": "Knowledge Chat",
  "/documents": "Documents",
  "/memory": "Organizational Memory",
  "/graph": "Knowledge Graph",
  "/discovery": "Forgotten Knowledge Discovery",
  "/decisions": "Decisions & Insights",
  "/settings": "Settings",
};

function RoutedWorkspace() {
  const { pathname } = useLocation();
  const pageTitle = ROUTE_TITLES[pathname] || "Project Echo";

  return (
    <AppLayout pageTitle={pageTitle}>
      <Routes>
        <Route path="/" element={<Dashboard />} />
        <Route path="/chat" element={<KnowledgeChat />} />
        <Route path="/documents" element={<Documents />} />
        <Route path="/memory" element={<OrganizationalMemory />} />
        <Route path="/graph" element={<KnowledgeGraph />} />
        <Route path="/discovery" element={<Discovery />} />
        <Route path="/decisions" element={<Decisions />} />
        <Route path="/settings" element={<Settings />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </AppLayout>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <ScopeProvider>
        <RoutedWorkspace />
        <Toaster theme="dark" position="bottom-right" richColors />
      </ScopeProvider>
    </BrowserRouter>
  );
}
