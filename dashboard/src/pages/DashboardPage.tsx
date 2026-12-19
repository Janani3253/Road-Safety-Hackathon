import { useEffect, useState } from "react";
import { fetchIncidents } from "../services/api";
import type { Incident } from "../types/api";
import { createSingleFlight } from "../utils/singleFlight";

export function DashboardPage() {
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    const refresh = createSingleFlight(async () => {
      try {
        const result = await fetchIncidents();
        if (active) {
          setIncidents(result.items);
          setError("");
        }
      } catch (caught) {
        if (active) {
          setError(caught instanceof Error ? caught.message : "API unavailable");
        }
      } finally {
        if (active) setLoading(false);
      }
    });
    void refresh();
    const interval = window.setInterval(() => void refresh(), 5000);
    return () => {
      active = false;
      window.clearInterval(interval);
    };
  }, []);

  const activeIncidents = incidents.filter(
    (incident) => !["cancelled", "completed"].includes(incident.status),
  );
  const metrics = [
    { label: "Active incidents", value: String(activeIncidents.length), hint: "Live incident lifecycle", icon: "⌁", tone: "red" },
    { label: "Auto-escalated", value: String(activeIncidents.filter((incident) => incident.auto_escalated_at !== null).length), hint: "Server deadline reached · no response", icon: "＋", tone: "amber" },
    { label: "Pending verification", value: String(activeIncidents.filter((item) => item.verification_status === "pending").length), hint: "Awaiting user response", icon: "⌂", tone: "amber" },
    { label: "Critical severity", value: String(activeIncidents.filter((item) => item.severity === "critical").length), hint: "Live severity count", icon: "◷", tone: "red" },
  ];

  return (
    <>
      <div className="notice-banner"><span className="notice-icon">i</span><span><strong>Human-approved coordination</strong> — incident data is live; dispatch and hospital calls are not automated.</span><span className="notice-tag">SAFETY</span></div>
      <div className="metrics-grid">
        {metrics.map((metric) => (
          <article className="metric-card" key={metric.label}>
            <div className={`metric-icon metric-icon--${metric.tone}`}>{metric.icon}</div>
            <p className="metric-label">{metric.label}</p>
            <div className="metric-value">{metric.value}</div>
            <p className="metric-hint">{metric.hint}</p>
          </article>
        ))}
      </div>
      <div className="dashboard-grid">
        <section className="panel activity-panel">
          <div className="panel-heading"><div><h2>Incident activity</h2><p>Current operational queue</p></div><span className="panel-badge">LIVE DATA</span></div>
          {error ? <div className="api-error" role="alert">{error}</div> : null}
          {loading && activeIncidents.length === 0 ? <p className="inline-status" role="status">Loading incident data…</p> : null}
          {!loading && !error && activeIncidents.length === 0 ? (
            <div className="empty-state"><div className="empty-icon">⌁</div><h3>No active incidents</h3><p>The live incident queue is empty or all incidents are closed.</p></div>
          ) : activeIncidents.length > 0 ? (
            <div className="incident-preview-list">
              {activeIncidents.slice(0, 8).map((incident) => (
                <div className="incident-preview" key={incident.id}>
                  <span className={`severity severity--${incident.severity}`}>{incident.severity}</span>
                  <strong>INC-{incident.id}</strong>
                  <span>{incident.location_description ?? "Location not recorded"}</span>
                  <small>
                    {incident.auto_escalated_at
                      ? "Auto-escalated · no user response"
                      : incident.verification_status}
                  </small>
                </div>
              ))}
            </div>
          ) : null}
        </section>
        <section className="panel status-panel">
          <div className="panel-heading"><div><h2>System status</h2><p>Available service signals</p></div><span className="service-symbol api-symbol" aria-hidden="true">✓</span></div>
          <div className="service-row"><span className="service-symbol api-symbol">↗</span><div><strong>REST API</strong><small>Liveness check shown in the top bar</small></div><span className="service-state">SEE HEADER</span></div>
          <div className="service-row"><span className="service-symbol db-symbol">▤</span><div><strong>Supabase PostgreSQL</strong><small>Connection state is not checked on this page</small></div><span className="service-state">NOT CHECKED</span></div>
          <div className="service-row"><span className="service-symbol ws-symbol">⌁</span><div><strong>Incident refresh</strong><small>5-second polling; coordination events use WebSocket</small></div><span className="service-state">POLL + WS</span></div>
          <div className="status-footnote"><span>!</span> Use the backend status endpoint to verify database readiness. WebSocket delivery is used for coordination updates; incident lists also refresh by polling.</div>
        </section>
      </div>
      <div className="bottom-strip"><span className="bottom-mark">✳</span><div><strong>Human-led emergency coordination.</strong><span> Verify recommendations and resource availability before acting.</span></div><span className="bottom-version">SAFETY FIRST</span></div>
    </>
  );
}

