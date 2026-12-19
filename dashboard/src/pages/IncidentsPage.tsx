import { useEffect, useRef, useState } from "react";
import type {
  CoordinationOverview,
  Incident,
  RescueMatchingResponse,
  VictimAssessment,
} from "../types/api";
import { useAuth } from "../auth/AuthContext";
import {
  assignAmbulance,
  fetchAssessments,
  fetchCoordination,
  fetchIncident,
  fetchIncidents,
  fetchRescueMatching,
  createHospitalRequest,
  cancelHospitalRequest,
  mockHospitalCall,
  selectHospital,
  updateRescueProgress,
} from "../services/api";
import { ApiError } from "../services/api";

const NEXT_RESCUE_STATUS: Record<string, string> = {
  assigned: "en_route",
  en_route: "arrived",
  arrived: "transporting",
  transporting: "completed",
};

export function IncidentsPage() {
  const auth = useAuth();
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [incident, setIncident] = useState<Incident | null>(null);
  const [assessments, setAssessments] = useState<VictimAssessment[]>([]);
  const [matching, setMatching] = useState<RescueMatchingResponse | null>(null);
  const [matchingError, setMatchingError] = useState("");
  const [coordination, setCoordination] = useState<CoordinationOverview | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [requestNotes, setRequestNotes] = useState("");
  const incidentsRefreshInProgress = useRef(false);
  const selectedRefreshInProgress = useRef(false);
  const selectedIdRef = useRef(selectedId);
  const actorId =
    auth.user?.role === "dispatcher" || auth.user?.role === "admin"
      ? auth.user.id
      : null;

  async function refreshIncidents() {
    if (incidentsRefreshInProgress.current) return;
    incidentsRefreshInProgress.current = true;
    try {
      const result = await fetchIncidents();
      setIncidents(result.items);
      setSelectedId((current) => current ?? result.items[0]?.id ?? null);
      setError("");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not load incidents");
    } finally {
      setLoading(false);
      incidentsRefreshInProgress.current = false;
    }
  }

  async function refreshSelected(id: number) {
    if (selectedRefreshInProgress.current) return;
    selectedRefreshInProgress.current = true;
    try {
      const [detail, assessmentList, coordinationData] = await Promise.all([
        fetchIncident(id),
        fetchAssessments(id),
        fetchCoordination(id),
      ]);
      setIncident(detail);
      setAssessments(assessmentList);
      setCoordination(coordinationData);
      setError("");

      try {
        setMatching(await fetchRescueMatching(id));
        setMatchingError("");
      } catch (caught) {
        setMatching(null);
        setMatchingError(
          caught instanceof ApiError && caught.status === 409
            ? "Recommendations are available only for confirmed, active incidents."
            : caught instanceof Error
              ? caught.message
              : "Could not load recommendations.",
        );
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not load incident");
    } finally {
      selectedRefreshInProgress.current = false;
    }
  }

  useEffect(() => {
    selectedIdRef.current = selectedId;
  }, [selectedId]);

  useEffect(() => {
    void refreshIncidents();
    const interval = window.setInterval(() => void refreshIncidents(), 5000);
    return () => window.clearInterval(interval);
  }, []);

  useEffect(() => {
    if (selectedId === null) return;
    void refreshSelected(selectedId);
    const interval = window.setInterval(
      () => void refreshSelected(selectedId),
      5000,
    );
    return () => window.clearInterval(interval);
  }, [selectedId]);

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
      socket.onmessage = () => {
        void refreshIncidents();
        const selected = selectedIdRef.current;
        if (selected !== null) void refreshSelected(selected);
      };
      socket.onclose = () => {
        if (!stopped) reconnect = window.setTimeout(connect, 3000);
      };
      socket.onerror = () => socket?.close();
    };
    connect();
    return () => {
      stopped = true;
      if (reconnect !== null) window.clearTimeout(reconnect);
      socket?.close();
    };
  }, [auth.token]);

  async function runAction(action: () => Promise<unknown>) {
    try {
      await action();
      if (selectedId !== null) await refreshSelected(selectedId);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Coordination action failed");
    }
  }

  const latestAssessment = assessments[0] ?? null;
  const activeAssignment = coordination?.assignments[0] ?? null;

  return (
    <div className="live-layout">
      <section className="panel incident-list-panel">
        <div className="panel-heading">
          <div><h2>Incident queue</h2><p>Live polling every 5 seconds</p></div>
          <span className="panel-badge">{incidents.length} RECORDS</span>
        </div>
        {error ? (
          <div className="api-error" role="alert">
            {error}
            <button type="button" onClick={() => void refreshIncidents()}>
              Retry
            </button>
          </div>
        ) : null}
        {loading ? <p className="inline-status">Loading incidents…</p> : null}
        <div className="incident-list">
          {incidents.map((item) => (
            <button
              type="button"
              key={item.id}
              className={`incident-row ${selectedId === item.id ? "active" : ""}`}
              onClick={() => setSelectedId(item.id)}
            >
              <span className={`severity severity--${item.severity}`}>{item.severity}</span>
              <span><strong>INC-{item.id}</strong><small>{item.location_description ?? "Location not recorded"}</small></span>
              <span className="incident-state">
                {item.auto_escalated_at ? "auto-escalated" : item.verification_status}
              </span>
            </button>
          ))}
          {!loading && incidents.length === 0 ? (
            <div className="empty-state"><h3>No incidents reported</h3><p>The live incident queue is empty.</p></div>
          ) : null}
        </div>
      </section>

      <section className="panel incident-detail-panel">
        {incident ? (
          <>
            <div className="detail-heading">
              <div>
                <p className="eyebrow">INCIDENT #{incident.id}</p>
                <h2>{incident.accident_type ?? "Unclassified accident"}</h2>
              </div>
              <span className={`verification verification--${incident.verification_status}`}>
                {incident.verification_status}
              </span>
            </div>

            {error ? <div className="api-error">{error}</div> : null}

            <div className="detail-grid">
              <div>
                <h3>Operational data</h3>
                <dl className="detail-list">
                  <div><dt>Status</dt><dd>{incident.status}</dd></div>
                  <div><dt>Severity</dt><dd>{incident.severity}</dd></div>
                  <div><dt>Victims</dt><dd>{incident.victim_count}</dd></div>
                  <div><dt>Source</dt><dd>{incident.detection_source}</dd></div>
                  <div><dt>Reported</dt><dd>{new Date(incident.reported_at).toLocaleString()}</dd></div>
                  {incident.auto_escalated_at ? (
                    <div><dt>Escalation</dt><dd>Automatically escalated after no response at {new Date(incident.auto_escalated_at).toLocaleString()}</dd></div>
                  ) : null}
                </dl>
                {latestAssessment ? (
                  <>
                    <h3>Latest victim assessment</h3>
                    <dl className="detail-list">
                      <div><dt>Conscious</dt><dd>{latestAssessment.conscious_victim_count}</dd></div>
                      <div><dt>Unconscious</dt><dd>{latestAssessment.unconscious_victim_count}</dd></div>
                      <div><dt>Priority</dt><dd>{latestAssessment.priority}</dd></div>
                      <div><dt>Observations</dt><dd>{latestAssessment.observations ?? "None"}</dd></div>
                      <div><dt>Injuries</dt><dd>{latestAssessment.visible_injuries ?? "None"}</dd></div>
                    </dl>
                  </>
                ) : (
                  <p className="inline-status">No victim assessment recorded.</p>
                )}
              </div>

              <div className="map-panel">
                {incident.latitude !== null && incident.longitude !== null ? (
                  <iframe
                    title="Incident location map"
                    src={`https://www.openstreetmap.org/export/embed.html?bbox=${incident.longitude - 0.02}%2C${incident.latitude - 0.02}%2C${incident.longitude + 0.02}%2C${incident.latitude + 0.02}&layer=mapnik&marker=${incident.latitude}%2C${incident.longitude}`}
                  />
                ) : (
                  <div className="map-unavailable">GPS coordinates unavailable</div>
                )}
              </div>
            </div>

            {incident.verification_status !== "confirmed" ? (
              <div className="safety-note">Rescue coordination requires confirmed incident verification.</div>
            ) : null}

            <div className="coordination-grid">
              <section>
                <h3>Recommended ambulances</h3>
                {matching?.ambulance_recommendations.map((candidate) => (
                  <article className="candidate-card" key={candidate.id}>
                    <div><strong>{candidate.vehicle_number ?? `AMB-${candidate.id}`}</strong><span>{candidate.score.toFixed(1)} score</span></div>
                    <small>
                      {candidate.distance_km.toFixed(2)} km
                      {typeof candidate.estimated_travel_minutes === "number"
                        ? ` · estimated ${candidate.estimated_travel_minutes} min (not live ETA)`
                        : ""}
                      {" · "}{candidate.reasons.join(" ")}
                    </small>
                    {actorId !== null ? (
                    <button
                      type="button"
                      onClick={() => {
                        void runAction(() => assignAmbulance(incident.id, { ambulance_id: candidate.id, approved_by_user_id: actorId }));
                      }}
                    >Human-approved assignment</button>
                    ) : null}
                  </article>
                ))}
                {!matching?.ambulance_recommendations.length ? <p className="inline-status">No eligible ambulance recommendations.</p> : null}
                {matchingError ? <p className="api-error" role="alert">{matchingError}</p> : null}
              </section>

              <section>
                <h3>Recommended hospitals</h3>
                {matching?.hospital_recommendations.map((candidate) => (
                  <article className="candidate-card" key={candidate.id}>
                    {(() => {
                      const hospitalRequest = coordination?.hospital_requests.find(
                        (request) => request.hospital_id === candidate.id,
                      );
                      return (
                        <>
                    <div><strong>{candidate.name ?? `Hospital ${candidate.id}`}</strong><span>{candidate.score.toFixed(1)} score</span></div>
                    <small>
                      {candidate.distance_km.toFixed(2)} km
                      {typeof candidate.estimated_travel_minutes === "number"
                        ? ` · estimated ${candidate.estimated_travel_minutes} min (not live ETA)`
                        : ""}
                      {" · "}{candidate.reasons.join(" ")}
                    </small>
                    {hospitalRequest ? (
                      <>
                        <p className={`request-status request-status--${hospitalRequest.status}`}>
                          Hospital response: {hospitalRequest.status.replace(/_/g, " ")}
                        </p>
                        {hospitalRequest.demo_tracking ? (
                          <div className="demo-tracking-details" role="note">
                            <strong>DEMO GPS SIMULATION — NOT LIVE TRACKING</strong>
                            <span>
                              Synthetic ambulance position:{" "}
                              {hospitalRequest.assigned_ambulance_latitude?.toFixed(5) ?? "—"},{" "}
                              {hospitalRequest.assigned_ambulance_longitude?.toFixed(5) ?? "—"}
                            </span>
                            <span>
                              {hospitalRequest.distance_to_incident_km == null
                                ? "Direct-line distance unavailable"
                                : `${hospitalRequest.distance_to_incident_km.toFixed(2)} km direct-line distance; no road route or live ETA`}
                            </span>
                          </div>
                        ) : null}
                      </>
                    ) : null}
                    {actorId !== null && !hospitalRequest ? (
                      <button
                        type="button"
                        onClick={() => {
                          void runAction(() => createHospitalRequest(incident.id, {
                            hospital_id: candidate.id,
                            ...(requestNotes.trim() ? { request_notes: requestNotes.trim() } : {}),
                          }));
                        }}
                      >Dispatcher-approved request</button>
                    ) : null}
                    {actorId !== null && hospitalRequest?.status === "accepted" ? (
                      <button
                        type="button"
                        disabled={activeAssignment?.hospital_id !== null && activeAssignment?.hospital_id !== undefined}
                        onClick={() => {
                          void runAction(() => selectHospital(incident.id, { hospital_id: candidate.id, approved_by_user_id: actorId }));
                        }}
                      >Select accepted hospital</button>
                    ) : null}
                    {actorId !== null && hospitalRequest &&
                    ["pending", "information_requested"].includes(hospitalRequest.status) ? (
                      <button
                        className="secondary-action"
                        type="button"
                        onClick={() => {
                          void runAction(() => cancelHospitalRequest(incident.id, hospitalRequest.id));
                        }}
                      >Cancel pending request</button>
                    ) : null}
                    {actorId !== null ? (
                    <button
                      className="secondary-action"
                      type="button"
                      onClick={() => {
                        void runAction(() => mockHospitalCall(incident.id, { hospital_id: candidate.id, approved_by_user_id: actorId, notes: "Mock communication attempt from Phase 5 dashboard" }));
                      }}
                    >Record mock call attempt</button>
                    ) : null}
                        </>
                      );
                    })()}
                  </article>
                ))}
                {actorId !== null && (matching?.hospital_recommendations.length ?? 0) > 0 ? (
                  <label className="request-notes-field">
                    Dispatcher note for the selected request
                    <textarea
                      maxLength={2000}
                      value={requestNotes}
                      onChange={(event) => setRequestNotes(event.target.value)}
                      placeholder="Optional context for this hospital"
                    />
                  </label>
                ) : null}
                {!matching?.hospital_recommendations.length ? <p className="inline-status">No eligible hospital recommendations.</p> : null}
                {matchingError ? <p className="api-error" role="alert">{matchingError}</p> : null}
              </section>
            </div>

            {actorId !== null ? (
            <div className="approval-row">
              {activeAssignment && NEXT_RESCUE_STATUS[activeAssignment.status] ? (
                <button
                  type="button"
                  onClick={() => {
                    void runAction(() => updateRescueProgress(
                      incident.id,
                      activeAssignment.id,
                      { status: NEXT_RESCUE_STATUS[activeAssignment.status], approved_by_user_id: actorId },
                    ));
                  }}
                >Mark {NEXT_RESCUE_STATUS[activeAssignment.status].replace("_", " ")}</button>
              ) : null}
            </div>
            ) : null}

            <section className="timeline-panel">
              <h3>Hospital response requests</h3>
              {coordination?.hospital_requests.map((request) => (
                <div className="timeline-row" key={`hospital-request-${request.id}`}>
                  <span>{new Date(request.created_at).toLocaleTimeString()}</span>
                  <strong>{request.hospital_name}</strong>
                  <small>{request.status.replace(/_/g, " ")}{request.delivered_at ? " · acknowledged" : " · not acknowledged"}</small>
                </div>
              ))}
              {!coordination?.hospital_requests.length ? <p className="inline-status">No dispatcher-approved hospital requests for this incident.</p> : null}
            </section>

            <section className="timeline-panel">
              <h3>Rescue coordination timeline</h3>
              {coordination?.timeline.map((event) => (
                <div className="timeline-row" key={event.id}>
                  <span>{new Date(event.created_at).toLocaleTimeString()}</span>
                  <strong>{event.event_type}</strong>
                  <small>{event.status ?? "recorded"}</small>
                </div>
              ))}
              {!coordination?.timeline.length ? <p className="inline-status">No coordination events yet.</p> : null}
            </section>
          </>
        ) : (
          <div className="empty-state"><h3>Select an incident</h3><p>Incident details and coordination data will appear here.</p></div>
        )}
      </section>
    </div>
  );
}
