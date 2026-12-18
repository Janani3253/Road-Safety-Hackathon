import { Outlet, useLocation } from "react-router-dom";
import { BackendStatus } from "../components/BackendStatus";
import { Sidebar } from "../components/Sidebar";
import { useBackendHealth } from "../hooks/useBackendHealth";
import markUrl from "../assets/rescuepulse-mark.svg";
import { useAuth } from "../auth/AuthContext";

const pageTitles: Record<string, { title: string; subtitle: string }> = {
  "/": { title: "Command center", subtitle: "Emergency response overview" },
  "/incidents": { title: "Active incidents", subtitle: "Live incident coordination" },
  "/ambulances": { title: "Ambulances", subtitle: "Fleet availability · Phase 1 preview" },
  "/hospitals": { title: "Hospitals", subtitle: "Network directory · Phase 1 preview" },
  "/history": { title: "Rescue history", subtitle: "Past response activity · Phase 1 preview" },
  "/hospital": { title: "Hospital operations", subtitle: "Requests and operational readiness" },
  "/hospital-accounts": { title: "Hospital accounts", subtitle: "Admin-provisioned hospital access" },
};

export function DashboardLayout() {
  const auth = useAuth();
  const location = useLocation();
  const health = useBackendHealth();
  const page = pageTitles[location.pathname] ?? pageTitles["/"];

  return (
    <div className="app-shell">
      <Sidebar />
      <main className="main-panel">
        <header className="topbar">
          <div className="mobile-brand"><img className="brand-symbol" src={markUrl} alt="" /><strong>RescuePulse</strong></div>
          <div className="breadcrumbs"><span>{auth.user?.role === "hospital" ? "Hospital workspace" : "Workspace"}</span><span className="crumb-slash">/</span><strong>{page.title}</strong></div>
          <div className="topbar-actions">
            <button className="logout-button" type="button" onClick={auth.logout}>Logout</button>
            <BackendStatus health={health} />
            <span className="topbar-divider" />
            <div className={`clock-label backend-status--${health}`}>
              <span className="live-dot" />
              {health === "online"
                ? "API CONNECTED"
                : health === "offline"
                  ? "API UNAVAILABLE"
                  : "CHECKING API"}
            </div>
          </div>
        </header>
        <section className="page-content">
          <div className="page-heading">
            <div><p className="eyebrow">RESCUEPULSE AI <span>/</span> OPERATIONS</p><h1>{page.title}</h1><p className="page-subtitle">{page.subtitle}</p></div>
            <div className="date-chip"><span>◷</span> {auth.user?.role === "hospital" ? "Hospital operations" : "Response desk"}</div>
          </div>
          <Outlet />
        </section>
      </main>
    </div>
  );
}

