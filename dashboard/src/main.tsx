import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { DashboardLayout } from "./layouts/DashboardLayout";
import { DashboardPage } from "./pages/DashboardPage";
import { PlaceholderPage } from "./pages/PlaceholderPage";
import { IncidentsPage } from "./pages/IncidentsPage";
import "./styles.css";
import { AuthProvider, useAuth } from "./auth/AuthContext";
import { LoginPage } from "./pages/LoginPage";
import { Navigate, Outlet, useLocation } from "react-router-dom";
import { HospitalOperationsPage } from "./pages/HospitalOperationsPage";
import { HospitalAccountsPage } from "./pages/HospitalAccountsPage";

function ProtectedRoute() {
  const auth = useAuth();
  const location = useLocation();
  if (auth.loading) {
    return <main className="login-shell"><p role="status">Restoring session…</p></main>;
  }
  if (!auth.token) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }
  if (auth.sessionError) {
    return (
      <main className="login-shell">
        <section className="login-card">
          <h1>Session check unavailable</h1>
          <p role="alert">{auth.sessionError}</p>
          <button type="button" onClick={auth.retrySession}>Retry</button>
          <button type="button" onClick={auth.logout}>Sign out</button>
        </section>
      </main>
    );
  }
  if (!auth.user) {
    return <main className="login-shell"><p role="status">Checking account…</p></main>;
  }
  return <Outlet />;
}

function RoleRoute({ roles }: { roles: Array<"admin" | "dispatcher" | "operator" | "hospital"> }) {
  const auth = useAuth();
  if (!auth.user) return <main className="login-shell"><p role="status">Checking account…</p></main>;
  if (!roles.includes(auth.user.role)) {
    return <Navigate to={auth.user.role === "hospital" ? "/hospital" : "/access-denied"} replace />;
  }
  return <Outlet />;
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/access-denied" element={
            <main className="login-shell">
              <section className="login-card">
                <h1>Dashboard access unavailable</h1>
                <p className="page-subtitle">This account does not have access to this workspace.</p>
                <button type="button" onClick={() => {
                  localStorage.removeItem("rescuelpulse_access_token");
                  window.location.assign("/login");
                }}>Sign out</button>
              </section>
            </main>
          } />
          <Route element={<ProtectedRoute />}>
            <Route element={<RoleRoute roles={["admin", "dispatcher"]} />}>
              <Route element={<DashboardLayout />}>
                <Route index element={<DashboardPage />} />
                <Route path="incidents" element={<IncidentsPage />} />
                <Route path="ambulances" element={<PlaceholderPage name="Ambulances" />} />
                <Route path="hospitals" element={<PlaceholderPage name="Hospitals" />} />
                <Route path="history" element={<PlaceholderPage name="Rescue history" />} />
                <Route element={<RoleRoute roles={["admin"]} />}>
                  <Route path="hospital-accounts" element={<HospitalAccountsPage />} />
                </Route>
              </Route>
            </Route>
            <Route element={<RoleRoute roles={["hospital"]} />}>
              <Route element={<DashboardLayout />}>
                <Route path="hospital" element={<HospitalOperationsPage />} />
              </Route>
            </Route>
          </Route>
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  </React.StrictMode>,
);

