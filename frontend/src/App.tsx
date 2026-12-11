import { useEffect, useState } from "react";
import { AdminAuthModal } from "./components/AdminAuthModal";
import { Layout, type NavPage } from "./components/Layout";
import { BrandKnowledgePage } from "./pages/BrandKnowledgePage";
import { CampaignGeneratorPage } from "./pages/CampaignGeneratorPage";
import { CampaignHistoryPage } from "./pages/CampaignHistoryPage";
import { CustomersPage } from "./pages/CustomersPage";
import { DashboardPage } from "./pages/DashboardPage";
import { MonitoringPage } from "./pages/MonitoringPage";
import { adminApi, dashboardApi, setAdminToken } from "./services/api";
import type { HealthResponse } from "./types/api";

export function App() {
  const [page, setPage] = useState<NavPage>("dashboard");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [adminUser, setAdminUser] = useState<string | null>(null);
  const [authModalOpen, setAuthModalOpen] = useState(false);

  useEffect(() => {
    dashboardApi.getHealth().then(setHealth).catch(() => {});
    if (localStorage.getItem("dmps_admin_token")) {
      adminApi
        .me()
        .then((u) => setAdminUser(u.sub))
        .catch(() => setAdminToken(null));
    }
  }, []);

  const handleLogoutAdmin = () => {
    setAdminToken(null);
    setAdminUser(null);
  };

  return (
    <>
      <Layout
        activePage={page}
        onNavigate={setPage}
        health={health}
        adminUser={adminUser}
        onOpenAdminLogin={() => setAuthModalOpen(true)}
        onLogoutAdmin={handleLogoutAdmin}
      >
        {page === "dashboard" && <DashboardPage />}
        {page === "customers" && <CustomersPage />}
        {page === "knowledge" && <BrandKnowledgePage />}
        {page === "generator" && <CampaignGeneratorPage />}
        {page === "history" && <CampaignHistoryPage />}
        {page === "monitoring" && <MonitoringPage adminUser={adminUser} />}
      </Layout>

      <AdminAuthModal
        open={authModalOpen}
        onClose={() => setAuthModalOpen(false)}
        onAuthenticated={(username) => setAdminUser(username)}
      />
    </>
  );
}

export default App;
