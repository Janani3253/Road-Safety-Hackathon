import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import {
  acknowledgeHospitalRequest,
  fetchHospitalOperations,
  respondToHospitalRequest,
  updateHospitalOperations,
} from "../services/api";
import type { HospitalOperationsOverview, HospitalRequest } from "../types/api";

type Decision = "accepted" | "rejected" | "information_requested";
type DepartmentStatus = "" | "ready" | "limited" | "unavailable";

function requestStatusLabel(status: HospitalRequest["status"]) {
  return status.replace(/_/g, " ");
}

export function HospitalOperationsPage() {
  const [overview, setOverview] = useState<HospitalOperationsOverview | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [departmentStatus, setDepartmentStatus] = useState<DepartmentStatus>("");
  const [facilitiesText, setFacilitiesText] = useState("");
  const [operationsDirty, setOperationsDirty] = useState(false);
  const [selectedDecision, setSelectedDecision] = useState<{
    requestId: number;
    decision: Decision;
  } | null>(null);
  const [decisionText, setDecisionText] = useState("");
  const refreshInProgress = useRef(false);

  async function refresh() {
    if (refreshInProgress.current) return;
    refreshInProgress.current = true;
    try {
      const result = await fetchHospitalOperations();
      setOverview(result);
      setError("");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not load hospital requests.");
    } finally {
      setLoading(false);
      refreshInProgress.current = false;
    }
  }

  useEffect(() => {
    void refresh();
    const interval = window.setInterval(() => void refresh(), 10000);
    return () => window.clearInterval(interval);
  }, []);

  useEffect(() => {
    if (!overview || operationsDirty) return;
    setDepartmentStatus(overview.hospital.emergency_department_status ?? "");
    setFacilitiesText((overview.hospital.facilities ?? []).join(", "));
  }, [overview, operationsDirty]);

  async function acknowledge(requestId: number) {
    setBusy(true);
    try {
      await acknowledgeHospitalRequest(requestId);
      await refresh();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not acknowledge this request.");
    } finally {
      setBusy(false);
    }
  }

  async function submitDecision() {
    if (!selectedDecision) return;
    setBusy(true);
    try {
      await respondToHospitalRequest(selectedDecision.requestId, {
        decision: selectedDecision.decision,
        ...(selectedDecision.decision === "rejected"
          ? { response_reason: decisionText.trim() }
          : {}),
        ...(selectedDecision.decision === "information_requested"
          ? { information_request: decisionText.trim() }
          : {}),
      });
      setSelectedDecision(null);
      setDecisionText("");
      await refresh();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not submit the response.");
    } finally {
      setBusy(false);
    }
  }

  async function respond(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await submitDecision();
  }

  async function saveOperations(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    try {
      await updateHospitalOperations({
        emergency_department_status:
          departmentStatus === "" ? null : departmentStatus,
        facilities: facilitiesText
          .split(",")
          .map((facility) => facility.trim())
          .filter(Boolean),
      });
      setOperationsDirty(false);
      await refresh();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not update operations.");
    } finally {
      setBusy(false);
    }
  }

  const metrics = overview
    ? [
        ["Awaiting response", overview.pending_count, "amber"],
        ["Accepted", overview.accepted_count, "green"],
        ["Rejected", overview.rejected_count, "red"],
        ["Expired", overview.expired_count, "amber"],
        ["Active accepted cases", overview.currently_accepted_count, "blue"],
      ] as const
    : [];

  return (
    <div className="hospital-workspace">
      {error ? (
        <div className="api-error" role="alert">
          <span>{error}</span>
          <button type="button" onClick={() => void refresh()}>Retry</button>
        </div>
      ) : null}
      {loading && !overview ? <p className="inline-status" role="status">Loading hospital operations…</p> : null}
      {overview ? (
        <>
          <div className="notice-banner">
            <span className="notice-icon" aria-hidden="true">i</span>
            <span>Requests are coordination records only. No real hospital call or dispatch is placed. Bed counts and live capacity are not available in this system.</span>
          </div>
          <section className="hospital-metrics" aria-label="Hospital request summary">
            {metrics.map(([label, value, tone]) => (
              <article className="metric-card hospital-metric" key={label}>
                <p className="metric-label">{label}</p>
                <strong className="metric-value">{value}</strong>
                <span className={`hospital-metric-dot hospital-metric-dot--${tone}`} />
              </article>
            ))}
          </section>

          <div className="hospital-columns">
            <section className="panel hospital-requests-panel">
              <div className="panel-heading">
                <div>
                  <h2>Incoming incident requests</h2>
                  <p>Automatically refreshed every 10 seconds · acknowledge receipt before responding</p>
                </div>
                <button className="secondary-button" type="button" onClick={() => void refresh()}>Refresh</button>
              </div>
              {overview.requests.length === 0 ? (
                <div className="empty-state">
                  <h3>No hospital requests</h3>
                  <p>Dispatcher-approved requests addressed to this hospital will appear here.</p>
                </div>
              ) : (
                <div className="hospital-request-list">
                  {overview.requests.map((request) => (
                    <article className="hospital-request-card" key={request.id}>
                      <div className="hospital-request-heading">
                        <div>
                          <p className="eyebrow">INCIDENT #{request.incident_id}</p>
                          <h3>{request.incident.accident_type ?? "Unclassified incident"}</h3>
                        </div>
                        <span className={`request-status request-status--${request.status}`}>
                          {requestStatusLabel(request.status)}
                        </span>
                      </div>
                      <dl className="detail-list">
                        <div><dt>Incident status</dt><dd>{request.incident.status.replace(/_/g, " ")}</dd></div>
                        <div><dt>Location</dt><dd>{request.incident.location_description ?? "Not recorded"}</dd></div>
                        <div><dt>Victims reported</dt><dd>{request.incident.assessment?.total_victim_count ?? request.incident.victim_count}</dd></div>
                        {request.incident.assessment ? (
                          <>
                            <div><dt>Conscious / unconscious</dt><dd>{request.incident.assessment.conscious_victim_count} / {request.incident.assessment.unconscious_victim_count}</dd></div>
                            <div><dt>Visible injuries</dt><dd>{request.incident.assessment.visible_injuries ?? "Not recorded"}</dd></div>
                            <div><dt>Observations</dt><dd>{request.incident.assessment.observations ?? "Not recorded"}</dd></div>
                          </>
                        ) : null}
                      </dl>
                      {request.request_notes ? <p className="hospital-request-note"><strong>Dispatcher note:</strong> {request.request_notes}</p> : null}
                      {request.response_reason ? <p className="hospital-request-note"><strong>Response:</strong> {request.response_reason}</p> : null}
                      {request.information_request ? <p className="hospital-request-note"><strong>Information requested:</strong> {request.information_request}</p> : null}
                      {request.status === "pending" && !request.delivered_at ? (
                        <button className="primary-button" type="button" disabled={busy} onClick={() => void acknowledge(request.id)}>
                          Acknowledge receipt
                        </button>
                      ) : null}
                      {request.status === "pending" && request.delivered_at ? (
                        <div className="hospital-response-actions">
                          <button className="primary-button" type="button" disabled={busy} onClick={() => {
                            setSelectedDecision({ requestId: request.id, decision: "accepted" });
                            setDecisionText("");
                          }}>Accept request</button>
                          <button className="secondary-button" type="button" disabled={busy} onClick={() => {
                            setSelectedDecision({ requestId: request.id, decision: "information_requested" });
                            setDecisionText("");
                          }}>Request information</button>
                          <button className="danger-button" type="button" disabled={busy} onClick={() => {
                            setSelectedDecision({ requestId: request.id, decision: "rejected" });
                            setDecisionText("");
                          }}>Reject request</button>
                        </div>
                      ) : null}
                      {selectedDecision?.requestId === request.id &&
                      selectedDecision.decision !== "accepted" ? (
                        <form className="decision-form" onSubmit={(event) => void respond(event)}>
                          <label>
                            {selectedDecision.decision === "rejected" ? "Reason for rejection" : "Information needed"}
                            <textarea required maxLength={2000} value={decisionText} onChange={(event) => setDecisionText(event.target.value)} />
                          </label>
                          <button className="primary-button" type="submit" disabled={busy || !decisionText.trim()}>
                            {busy ? "Submitting…" : "Submit response"}
                          </button>
                          <button className="secondary-button" type="button" onClick={() => setSelectedDecision(null)}>Cancel</button>
                        </form>
                      ) : null}
                      {selectedDecision?.requestId === request.id &&
                      selectedDecision.decision === "accepted" ? (
                        <div className="decision-confirm">
                          <p>Accept this request for incident #{request.incident_id}?</p>
                          <button className="primary-button" type="button" disabled={busy} onClick={() => void submitDecision()}>
                            Confirm acceptance
                          </button>
                          <button className="secondary-button" type="button" onClick={() => setSelectedDecision(null)}>Cancel</button>
                        </div>
                      ) : null}
                    </article>
                  ))}
                </div>
              )}
            </section>

            <section className="panel hospital-operations-panel">
              <div className="panel-heading">
                <div><h2>Operational readiness</h2><p>Only fields currently supported by RescuePulse</p></div>
              </div>
              <p className="hospital-name">{overview.hospital.name}</p>
              <p className="inline-status">{overview.hospital.address ?? "Address not recorded"}</p>
              <form className="operations-form" onSubmit={(event) => void saveOperations(event)}>
                <label>
                  Emergency department status
                  <select value={departmentStatus} onChange={(event) => {
                    const value = event.target.value;
                    setDepartmentStatus(
                      value === "ready" || value === "limited" || value === "unavailable"
                        ? value
                        : "",
                    );
                    setOperationsDirty(true);
                  }}>
                    <option value="">Not reported</option>
                    <option value="ready">Ready</option>
                    <option value="limited">Limited</option>
                    <option value="unavailable">Unavailable</option>
                  </select>
                </label>
                <label>
                  Supported facilities (comma separated)
                  <textarea maxLength={4096} value={facilitiesText} onChange={(event) => {
                    setFacilitiesText(event.target.value);
                    setOperationsDirty(true);
                  }} placeholder="Emergency department, imaging" />
                </label>
                <button className="primary-button" type="submit" disabled={busy || !operationsDirty}>
                  {busy ? "Saving…" : "Save operational status"}
                </button>
              </form>
              <p className="hospital-data-timestamp">
                Last updated: {overview.hospital.operational_data_updated_at
                  ? new Date(overview.hospital.operational_data_updated_at).toLocaleString()
                  : "Not reported"}
              </p>
            </section>
          </div>
        </>
      ) : null}
    </div>
  );
}
