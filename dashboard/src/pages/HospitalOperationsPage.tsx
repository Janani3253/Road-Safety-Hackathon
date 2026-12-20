import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { useAuth } from "../auth/AuthContext";
import {
  acceptSharedIncident,
  acknowledgeHospitalRequest,
  advanceDemoTracking,
  assignHospitalAmbulance,
  createDemoAmbulance,
  fetchHospitalMonitoring,
  fetchHospitalOperations,
  releaseSharedIncident,
  respondToHospitalRequest,
  updateHospitalOperations,
  updateSharedIncidentStage,
} from "../services/api";
import type {
  HospitalMonitoringOverview,
  HospitalOperationsOverview,
  HospitalRequest,
  HospitalResponseStage,
} from "../types/api";

const STAGE_LABELS: Record<HospitalResponseStage, string> = {
  accepted: "Accepted",
  ambulance_dispatched: "Ambulance Dispatched",
  reached_scene: "Ambulance Reached Accident Location",
  patient_picked_up: "Patient Picked Up",
  reached_hospital: "Patient Reached Hospital",
  treatment_in_progress: "Treatment in Progress",
  resolved: "Resolved",
};

type Decision = "accepted" | "rejected" | "information_requested";
type DepartmentStatus = "" | "ready" | "limited" | "unavailable";

function requestStatusLabel(status: HospitalRequest["status"]) {
  return status.replace(/_/g, " ");
}

export function HospitalOperationsPage() {
  const auth = useAuth();
  const [overview, setOverview] = useState<HospitalOperationsOverview | null>(null);
  const [monitoring, setMonitoring] = useState<HospitalMonitoringOverview | null>(null);
  const [releaseTargetId, setReleaseTargetId] = useState<number | null>(null);
  const [releaseReason, setReleaseReason] = useState("");
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [wsConnected, setWsConnected] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [departmentStatus, setDepartmentStatus] = useState<DepartmentStatus>("");
  const [facilitiesText, setFacilitiesText] = useState("");
  const [demoVehicleNumber, setDemoVehicleNumber] = useState("DEMO-AMB-01");
  const [demoLatitude, setDemoLatitude] = useState("");
  const [demoLongitude, setDemoLongitude] = useState("");
  const [operationsDirty, setOperationsDirty] = useState(false);
  const [selectedDecision, setSelectedDecision] = useState<{
    requestId: number;
    decision: Decision;
  } | null>(null);
  const [decisionText, setDecisionText] = useState("");
  const [selectedAmbulances, setSelectedAmbulances] = useState<Record<number, string>>({});
  const refreshInProgress = useRef(false);

  async function refresh() {
    if (refreshInProgress.current) return;
    refreshInProgress.current = true;
    try {
      const [result, monitoringData] = await Promise.all([
        fetchHospitalOperations(),
        fetchHospitalMonitoring(),
      ]);
      setOverview(result);
      setMonitoring(monitoringData);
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
    const interval = window.setInterval(
      () => void refresh(),
      wsConnected ? 30000 : 10000,
    );
    return () => window.clearInterval(interval);
  }, [wsConnected]);

  useEffect(() => {
    const token = auth.token;
    if (!token) return;
    const base = (import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000")
      .replace(/\/+$/, "")
      .replace(/^http/, "ws");
    let socket: WebSocket | null = null;
    let reconnect: number | null = null;
    let stopped = false;

    const connect = () => {
      if (stopped) return;
      socket = new WebSocket(`${base}/api/v1/ws`, [`bearer.${token}`]);
      socket.onopen = () => setWsConnected(true);
      socket.onmessage = () => {
        void refresh();
      };
      socket.onclose = () => {
        setWsConnected(false);
        if (!stopped) reconnect = window.setTimeout(connect, 3000);
      };
      socket.onerror = () => socket?.close();
    };
    connect();
    return () => {
      stopped = true;
      setWsConnected(false);
      if (reconnect !== null) window.clearTimeout(reconnect);
      socket?.close();
    };
  }, [auth.token]);

  useEffect(() => {
    if (!overview || operationsDirty) return;
    setDepartmentStatus(overview.hospital.emergency_department_status ?? "");
    setFacilitiesText((overview.hospital.facilities ?? []).join(", "));
  }, [overview, operationsDirty]);

  useEffect(() => {
    if (!overview) return;
    if (!demoLatitude && overview.hospital.latitude != null) {
      setDemoLatitude(String(overview.hospital.latitude));
    }
    if (!demoLongitude && overview.hospital.longitude != null) {
      setDemoLongitude(String(overview.hospital.longitude));
    }
  }, [overview, demoLatitude, demoLongitude]);

  async function acknowledge(requestId: number) {
    setBusy(true);
    setSuccess("");
    try {
      await acknowledgeHospitalRequest(requestId);
      setSuccess("Request receipt acknowledged. You can now accept, reject, or request information.");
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
    setSuccess("");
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
      setSuccess(`Response submitted: ${selectedDecision.decision.replace(/_/g, " ")}.`);
      setSelectedDecision(null);
      setDecisionText("");
      await refresh();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not submit the response.");
    } finally {
      setBusy(false);
    }
  }

  async function assignAmbulance(requestId: number) {
    const ambulanceId = Number(selectedAmbulances[requestId]);
    if (!ambulanceId) {
      setError("Select an available ambulance first.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await assignHospitalAmbulance(requestId, ambulanceId);
      setSelectedAmbulances((current) => ({ ...current, [requestId]: "" }));
      await refresh();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not assign this ambulance.");
    } finally {
      setBusy(false);
    }
  }

  async function addDemoAmbulance(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await createDemoAmbulance({
        vehicle_number: demoVehicleNumber.trim(),
        latitude: Number(demoLatitude),
        longitude: Number(demoLongitude),
      });
      await refresh();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not create the demo ambulance.");
    } finally {
      setBusy(false);
    }
  }

  async function advanceTracking(requestId: number) {
    setBusy(true);
    setError("");
    try {
      await advanceDemoTracking(requestId);
      await refresh();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not advance demo tracking.");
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
    setSuccess("");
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
      setSuccess("Hospital readiness and facilities updated.");
      await refresh();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not update operations.");
    } finally {
      setBusy(false);
    }
  }

  async function handleAcceptShared(incidentId: number) {
    setBusy(true);
    setError("");
    setSuccess("");
    try {
      await acceptSharedIncident(incidentId);
      setSuccess(`INC-${incidentId} accepted. Your hospital is now assigned.`);
      await refresh();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not accept incident.");
      await refresh();
    } finally {
      setBusy(false);
    }
  }

  async function handleStageChange(incidentId: number, stage: HospitalResponseStage) {
    setBusy(true);
    setError("");
    setSuccess("");
    try {
      await updateSharedIncidentStage(incidentId, stage);
      setSuccess(`INC-${incidentId} updated to ${STAGE_LABELS[stage]}.`);
      await refresh();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not update status.");
    } finally {
      setBusy(false);
    }
  }

  async function handleReleaseSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (releaseTargetId === null || releaseReason.trim().length < 3) return;
    setBusy(true);
    setError("");
    setSuccess("");
    try {
      await releaseSharedIncident(releaseTargetId, releaseReason.trim());
      setSuccess(`INC-${releaseTargetId} released back to UNASSIGNED.`);
      setReleaseTargetId(null);
      setReleaseReason("");
      await refresh();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not release incident.");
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
      {success ? (
        <div className="hospital-success" role="status">
          {success}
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

          {monitoring ? (
            <section className="panel hospital-requests-panel">
              <div className="panel-heading">
                <div>
                  <h2>Live shared emergency monitor</h2>
                  <p>
                    {wsConnected
                      ? "Live WebSocket updates active · fallback polling every 30 seconds"
                      : "Auto-refreshing every 10 seconds"}{" "}
                    · {monitoring.hospital_name}
                  </p>
                </div>
                <button className="secondary-button" type="button" onClick={() => void refresh()}>
                  Refresh
                </button>
              </div>
              <section className="hospital-metrics" aria-label="Shared monitoring summary">
                {[
                  ["Total incidents", monitoring.summary.total_incidents, "blue"],
                  ["Unassigned", monitoring.summary.unassigned_incidents, "red"],
                  ["Assigned to us", monitoring.summary.assigned_to_me, "green"],
                  ["Other hospitals", monitoring.summary.assigned_to_others, "amber"],
                  ["Dispatched", monitoring.summary.ambulances_dispatched, "blue"],
                  ["Resolved", monitoring.summary.resolved_incidents, "green"],
                ].map(([label, value, tone]) => (
                  <article className="metric-card hospital-metric" key={String(label)}>
                    <p className="metric-label">{label}</p>
                    <strong className="metric-value">{value}</strong>
                    <span className={`hospital-metric-dot hospital-metric-dot--${tone}`} />
                  </article>
                ))}
              </section>
              {monitoring.incidents.length === 0 ? (
                <p className="inline-status">No active emergency incidents reported.</p>
              ) : (
                <div className="hospital-request-list">
                  {monitoring.incidents.map((item) => {
                    const isUnassigned = item.assignment_status === "unassigned";
                    const isMine = item.assignment_status === "assigned_to_me";
                    const isResolved =
                      item.response_stage === "resolved" || item.status === "completed";
                    const assignmentLabel = isUnassigned
                      ? "UNASSIGNED"
                      : isResolved
                        ? `Resolved - ${item.assigned_hospital_name ?? "Hospital"}`
                        : `Assigned - ${item.assigned_hospital_name ?? "Hospital"}`;
                    return (
                      <article className="hospital-request-card" key={`shared-${item.id}`}>
                        <div className="hospital-request-heading">
                          <div>
                            <p className="eyebrow">INC{String(item.id).padStart(3, "0")}</p>
                            <h3>{item.accident_type ?? "Emergency SOS"}</h3>
                          </div>
                          <span
                            className={`request-status request-status--${
                              isUnassigned ? "rejected" : isMine ? "accepted" : "pending"
                            }`}
                          >
                            {assignmentLabel}
                          </span>
                        </div>
                        <dl className="detail-list">
                          <div>
                            <dt>Location</dt>
                            <dd>
                              {item.location_description ??
                                (item.latitude != null && item.longitude != null
                                  ? `${item.latitude.toFixed(5)}, ${item.longitude.toFixed(5)}`
                                  : "Location not recorded")}
                            </dd>
                          </div>
                          <div>
                            <dt>GPS &amp; distance</dt>
                            <dd>
                              {item.latitude != null && item.longitude != null
                                ? `${item.latitude.toFixed(5)}, ${item.longitude.toFixed(5)}`
                                : "Not recorded"}
                              {item.distance_km != null ? ` · ${item.distance_km.toFixed(2)} km` : ""}
                            </dd>
                          </div>
                          <div>
                            <dt>Reported</dt>
                            <dd>{new Date(item.reported_at).toLocaleString()}</dd>
                          </div>
                          <div>
                            <dt>Emergency status</dt>
                            <dd>
                              {item.response_stage
                                ? STAGE_LABELS[item.response_stage]
                                : item.status.replace(/_/g, " ")}
                            </dd>
                          </div>
                          {isMine && item.reporter ? (
                            <>
                              <div><dt>Victim name</dt><dd>{item.reporter.full_name}</dd></div>
                              <div><dt>Victim phone</dt><dd>{item.reporter.phone_number ?? "Not provided"}</dd></div>
                              <div><dt>Emergency contact</dt><dd>{item.reporter.emergency_contact_name ?? "Not provided"} ({item.reporter.emergency_contact_relationship ?? "—"}) · {item.reporter.emergency_contact_phone ?? "Not provided"}</dd></div>
                            </>
                          ) : null}
                        </dl>
                        {isUnassigned ? (
                          <button
                            className="primary-button"
                            type="button"
                            disabled={busy}
                            onClick={() => void handleAcceptShared(item.id)}
                          >
                            Accept Incident &amp; Provide Ambulance
                          </button>
                        ) : null}
                        {isMine && !isResolved ? (
                          <div className="hospital-response-actions">
                            <label>
                              Update response stage
                              <select
                                disabled={busy}
                                value={item.response_stage ?? "accepted"}
                                onChange={(event) =>
                                  void handleStageChange(
                                    item.id,
                                    event.target.value as HospitalResponseStage,
                                  )
                                }
                              >
                                {(Object.keys(STAGE_LABELS) as HospitalResponseStage[]).map(
                                  (stageKey) => (
                                    <option key={stageKey} value={stageKey}>
                                      {STAGE_LABELS[stageKey]}
                                    </option>
                                  ),
                                )}
                              </select>
                            </label>
                            <button
                              className="danger-button"
                              type="button"
                              disabled={busy}
                              onClick={() => {
                                setReleaseTargetId(item.id);
                                setReleaseReason("");
                              }}
                            >
                              Unable to Respond
                            </button>
                          </div>
                        ) : null}
                        {releaseTargetId === item.id ? (
                          <form
                            className="decision-form"
                            onSubmit={(event) => void handleReleaseSubmit(event)}
                          >
                            <label>
                              Reason for releasing INC-{item.id}
                              <textarea
                                required
                                minLength={3}
                                maxLength={1000}
                                value={releaseReason}
                                onChange={(event) => setReleaseReason(event.target.value)}
                              />
                            </label>
                            <button
                              className="danger-button"
                              type="submit"
                              disabled={busy || releaseReason.trim().length < 3}
                            >
                              Confirm release
                            </button>
                            <button
                              className="secondary-button"
                              type="button"
                              onClick={() => setReleaseTargetId(null)}
                            >
                              Cancel
                            </button>
                          </form>
                        ) : null}
                      </article>
                    );
                  })}
                </div>
              )}
            </section>
          ) : null}

          <section className="panel demo-tracking-panel">
            <div className="panel-heading">
              <div>
                <h2>DEMO GPS simulation</h2>
                <p>Synthetic coordinates only. Requires DEMO_MODE_ENABLED on an isolated demo backend.</p>
              </div>
            </div>
            <div className="notice-banner" role="note">
              This is not a real ambulance, live GPS feed, road route, or dispatch. Do not use for emergency response.
            </div>
            <form className="operations-form" onSubmit={(event) => void addDemoAmbulance(event)}>
              <label>
                Demo vehicle label
                <input
                  required
                  maxLength={64}
                  value={demoVehicleNumber}
                  onChange={(event) => setDemoVehicleNumber(event.target.value)}
                />
              </label>
              <label>
                Starting latitude
                <input
                  type="number"
                  required
                  min={-90}
                  max={90}
                  step="any"
                  value={demoLatitude}
                  onChange={(event) => setDemoLatitude(event.target.value)}
                />
              </label>
              <label>
                Starting longitude
                <input
                  type="number"
                  required
                  min={-180}
                  max={180}
                  step="any"
                  value={demoLongitude}
                  onChange={(event) => setDemoLongitude(event.target.value)}
                />
              </label>
              <button className="secondary-button" type="submit" disabled={busy}>
                {busy ? "Creating…" : "Create DEMO ambulance"}
              </button>
            </form>
          </section>

          <div className="hospital-columns">
            <section className="panel hospital-requests-panel">
              <div className="panel-heading">
                <div>
                  <h2>Incoming incident requests</h2>
                  <p>
                    {wsConnected
                      ? "Live WebSocket updates active · fallback polling every 30 seconds"
                      : "Auto-refreshing every 10 seconds"}{" "}
                    · acknowledge receipt before responding
                  </p>
                </div>
                <button className="secondary-button" type="button" onClick={() => void refresh()}>Refresh</button>
              </div>
              {overview.requests.length === 0 ? (
                <div className="empty-state">
                  <h3>No hospital requests</h3>
                  <p>Automatic or dispatcher-created requests addressed to this hospital will appear here.</p>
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
                        <div><dt>Incident ID</dt><dd>INC-{request.incident_id}</dd></div>
                        <div><dt>Incident status</dt><dd>{request.incident.status.replace(/_/g, " ")}</dd></div>
                        <div><dt>Severity</dt><dd>{request.incident.severity.toUpperCase()}</dd></div>
                        <div><dt>Reported</dt><dd>{new Date(request.incident.created_at).toLocaleString()}</dd></div>
                        <div><dt>Location</dt><dd>
                          {request.incident.location_description ??
                            (request.incident.latitude != null && request.incident.longitude != null
                              ? `${request.incident.latitude.toFixed(5)}, ${request.incident.longitude.toFixed(5)}`
                              : "Location not recorded")}
                        </dd></div>
                        <div><dt>GPS coordinates</dt><dd>
                          {request.incident.latitude == null || request.incident.longitude == null
                            ? "Not recorded"
                            : `${request.incident.latitude.toFixed(5)}, ${request.incident.longitude.toFixed(5)}`}
                        </dd></div>
                        {request.incident.reporter ? (
                          <>
                            <div><dt>Victim name</dt><dd>{request.incident.reporter.full_name}</dd></div>
                            <div><dt>Victim phone</dt><dd>{request.incident.reporter.phone_number ?? "Not provided"}</dd></div>
                            <div><dt>Victim email</dt><dd>{request.incident.reporter.email}</dd></div>
                            <div><dt>Emergency contact</dt><dd>{request.incident.reporter.emergency_contact_name ?? "Not provided"}</dd></div>
                            <div><dt>Relationship</dt><dd>{request.incident.reporter.emergency_contact_relationship ?? "Not provided"}</dd></div>
                            <div><dt>Emergency phone</dt><dd>{request.incident.reporter.emergency_contact_phone ?? "Not provided"}</dd></div>
                          </>
                        ) : null}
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
                      {request.assigned_ambulance ? (
                        <p className="hospital-request-note">
                          <strong>Assigned ambulance:</strong> {request.assigned_ambulance}
                          {request.assignment_status ? ` · ${request.assignment_status.replace(/_/g, " ")}` : ""}
                          {request.assignment_created_at ? ` · assigned ${new Date(request.assignment_created_at).toLocaleString()}` : ""}
                        </p>
                      ) : null}
                      {request.ambulance_location_updated_at ? (
                        <p className="hospital-request-note">
                          <strong>Last ambulance location update:</strong>{" "}
                          {new Date(request.ambulance_location_updated_at).toLocaleString()}
                        </p>
                      ) : null}
                      {request.demo_tracking ? (
                        <div className="demo-tracking-details">
                          <p className="hospital-request-note">
                            <strong>DEMO GPS SIMULATION — NOT LIVE TRACKING</strong>
                          </p>
                          <p className="hospital-request-note">
                            Synthetic position: {request.assigned_ambulance_latitude?.toFixed(5) ?? "—"},{" "}
                            {request.assigned_ambulance_longitude?.toFixed(5) ?? "—"}
                            {request.distance_to_incident_km == null
                              ? ""
                              : ` · ${request.distance_to_incident_km.toFixed(2)} km direct-line distance`}
                          </p>
                          {request.status === "accepted" ? (
                            <button
                              className="secondary-button"
                              type="button"
                              disabled={busy}
                              onClick={() => void advanceTracking(request.id)}
                            >
                              Advance DEMO vehicle one step
                            </button>
                          ) : null}
                        </div>
                      ) : null}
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
                      {request.status === "accepted" && !request.assigned_ambulance ? (
                        <div className="hospital-response-actions">
                          {overview.available_ambulances.length === 0 ? (
                            <p className="inline-status">No available hospital-owned ambulances are recorded.</p>
                          ) : (
                            <>
                              <label>
                                Available ambulance
                                <select
                                  value={selectedAmbulances[request.id] ?? ""}
                                  onChange={(event) => setSelectedAmbulances((current) => ({
                                    ...current,
                                    [request.id]: event.target.value,
                                  }))}
                                >
                                  <option value="">Select ambulance</option>
                                  {overview.available_ambulances.map((ambulance) => (
                                    <option key={ambulance.id} value={ambulance.id}>
                                      {ambulance.vehicle_number}
                                      {ambulance.demo_tracking ? " · DEMO ONLY" : ""}
                                      {ambulance.location_updated_at
                                        ? ` · GPS ${new Date(ambulance.location_updated_at).toLocaleTimeString()}`
                                        : ""}
                                    </option>
                                  ))}
                                </select>
                              </label>
                              <button
                                className="primary-button"
                                type="button"
                                disabled={busy || !selectedAmbulances[request.id]}
                                onClick={() => void assignAmbulance(request.id)}
                              >
                                Assign ambulance
                              </button>
                            </>
                          )}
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
              <p className="inline-status">
                {[overview.hospital.address, overview.hospital.city, overview.hospital.state, overview.hospital.postal_code]
                  .filter(Boolean)
                  .join(", ") || "Address not recorded"}
              </p>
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
