import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { getStoredScope, saveStoredScope } from "../api/axios";
import { listNotifications, markNotificationRead } from "../api/discovery";

const ScopeContext = createContext(null);

export function ScopeProvider({ children }) {
  const initial = getStoredScope();
  const [organizationId, setOrganizationId] = useState(initial.organizationId);
  const [projectId, setProjectId] = useState(initial.projectId);
  const [principalId, setPrincipalId] = useState(initial.principalId);
  const [globalSearch, setGlobalSearch] = useState("");
  const [notifications, setNotifications] = useState([]);
  const [notificationsLoading, setNotificationsLoading] = useState(false);

  const updateScope = useCallback((next) => {
    const updated = {
      organizationId: (next.organizationId ?? organizationId).trim() || "org_demo",
      projectId: (next.projectId ?? projectId).trim() || "project_echo",
      principalId: (next.principalId ?? principalId).trim() || "dev-local-principal",
    };
    setOrganizationId(updated.organizationId);
    setProjectId(updated.projectId);
    setPrincipalId(updated.principalId);
    saveStoredScope(updated);
  }, [organizationId, projectId, principalId]);

  const refreshNotifications = useCallback(async () => {
    setNotificationsLoading(true);
    try {
      const res = await listNotifications({
        organizationId,
        projectId,
        principalId,
        limit: 15,
      });
      setNotifications(res.items || []);
    } catch {
      setNotifications([]);
    } finally {
      setNotificationsLoading(false);
    }
  }, [organizationId, projectId, principalId]);

  const markAsRead = useCallback(
    async (notificationId) => {
      const updated = await markNotificationRead({
        notificationId,
        organizationId,
        projectId,
        principalId,
      });
      setNotifications((prev) =>
        prev.map((item) => (item.id === notificationId ? updated : item))
      );
      return updated;
    },
    [organizationId, projectId, principalId]
  );

  useEffect(() => {
    refreshNotifications();
  }, [refreshNotifications]);

  return (
    <ScopeContext.Provider
      value={{
        organizationId,
        projectId,
        principalId,
        updateScope,
        globalSearch,
        setGlobalSearch,
        notifications,
        notificationsLoading,
        refreshNotifications,
        markAsRead,
      }}
    >
      {children}
    </ScopeContext.Provider>
  );
}

export function useScope() {
  const ctx = useContext(ScopeContext);
  if (!ctx) {
    throw new Error("useScope must be used within ScopeProvider");
  }
  return ctx;
}
