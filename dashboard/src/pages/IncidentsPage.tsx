import { useEffect, useRef, useState } from "react";
import type {
  CoordinationOverview,
  Hospital,
  Incident,
  RescueMatchingResponse,
  VictimAssessment,
} from "../types/api";
import { useAuth } from "../auth/AuthContext";
import {
  assignAmbulance,
  fetchAssessments,
  fetchCoordination,
  fetchHospitals,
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
  const [wsConnected, setWsConnected] = useState(false);
  const [requestNotes, setRequestNotes] = useState("");
  const [hospitals, setHospitals] = useState<Hospital[]>([]);
  const [manualHospitalId, setManualHospitalId] = useState("");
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
      setSelectedId((current) => {
        const nextId = current ?? result.items[0]?.id ?? null;
        if (nextId !== null) {
          const matched = result.items.find((item) => item.id === nextId);
          if (matched) setIncident(matched);
        }
        return nextId;
      });
      setError("");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not load incidents");
    } finally {
      setLoading(false);
      incidentsRefreshInProgress.current = false;
    }
  }

  async function refreshSelected(id: number, knownIncident?: Incident | null) {
    if (selectedRefreshInProgress.current) return;
    selectedRefreshInProgress.current = true;
    try {
      const detailPromise = knownIncident
        ? Promise.resolve(knownIncident)
        : fetchIncident(id);
      const [detail, assessmentList, coordinationData] = await Promise.all([
        detailPromise,
        fetchAssessments(id),
        fetchCoordination(id),
      ]);
      if (selectedIdRef.current !== id) return;
      setIncident(detail);
      setAssessments(assessmentList);
      setCoordination(coordinationData);
      setError("");

      if (
        detail.verification_status !== "confirmed" ||
        detail.status === "completed" ||
        detail.status === "cancelled"
      ) {
        setMatching(null);
        setMatchingError(
          detail.verification_status !== "confirmed"
            ? "Recommendations are available only for confirmed, active incidents."
            : "",
        );
      } else {
        try {
          const rec = await fetchRescueMatching(id);
          if (selectedIdRef.current === id) {
            setMatching(rec);
            setMatchingError("");
          }
        } catch (caught) {
          if (selectedIdRef.current !== id) return;
          setMatching(null);
          setMatchingError(
            caught instanceof ApiError && caught.status === 409
              ? "Recommendations are available only for confirmed, active incidents."
              : caught instanceof Error
                ? caught.message
                : "Could not load recommendations.",
          );
        }
      }
    } catch (caught) {
      if (selectedIdRef.current === id) {
        setError(caught instanceof Error ? caught.message : "Could not load incident");
      }
    } finally {
      selectedRefreshInProgress.current = false;
    }
  }

  useEffect(() => {
    selectedIdRef.current = selectedId;
  }, [selectedId]);

  useEffect(() => {
    if (actorId === null) return;
    void fetchHospitals()
      .then((items) => setHospitals(items))
      .catch(() => {
        // Non-blocking: manual selector falls back to empty if hospital directory fails.
      });
  }, [actorId]);

  useEffect(() => {
    void refreshIncidents();
    const interval = window.setInterval(
      () => void refreshIncidents(),
      wsConnected ? 30000 : 5000,
    );
    return () => window.clearInterval(interval);
  }, [wsConnected]);

  useEffect(() => {
    if (selectedId === null) return;
    const cached = incidents.find((item) => item.id === selectedId) ?? null;
    if (cached) {
      setIncident(cached);
    }
    setAssessments([]);
    setCoordination(null);
    setMatching(null);
    setMatchingError("");
    void refreshSelected(selectedId, cached);
    const interval = window.setInterval(
      () => void refreshSelected(selectedId),
      wsConnected ? 30000 : 5000,
    );
    return () => window.clearInterval(interval);
  }, [selectedId, wsConnected]);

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
        void refreshIncidents();
        const selected = selectedIdRef.current;
        if (selected !== null) void refreshSelected(selected);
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
  const requestedHospitalIds = new Set(
    (coordination?.hospital_requests ?? []).map((request) => request.hospital_id),
  );
  const eligibleManualHospitals = hospitals.filter(
    (hospital) =>
      hospital.status === "active" &&
      hospital.is_verified &&
      !requestedHospitalIds.has(hospital.id),
  );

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
              <span><strong>INC-{item.id}</strong><small>{item.location_description ?? (item.latitude != null && item.longitude != null ? `${item.latitude.toFixed(5)}, ${item.longitude.toFixed(5)}` : "Location not recorded")}</small></span>
              <span className="incident-state">
                {item.assigned_hospital_name
                  ? item.response_stage === "resolved" || item.status === "completed"
                    ? `Resolved - ${item.assigned_hospital_name}`
                    : `Assigned - ${item.assigned_hospital_name}`
                  : item.auto_escalated_at
                    ? "auto-escalated"
                    : "UNASSIGNED"}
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
                  <div><dt>Incident ID</dt><dd>INC-{incident.id}</dd></div>
                  <div><dt>Status</dt><dd>{incident.status}</dd></div>
                  <div><dt>Assigned hospital</dt><dd>{incident.assigned_hospital_name ?? "UNASSIGNED"}</dd></div>
                  {incident.response_stage ? (
                    <div><dt>Response stage</dt><dd>{incident.response_stage.replace(/_/g, " ")}</dd></div>
                  ) : null}
                  {incident.assigned_at ? (
                    <div><dt>Accepted at</dt><dd>{new Date(incident.assigned_at).toLocaleString()}</dd></div>
                  ) : null}
                  <div><dt>Severity</dt><dd>{incident.severity}</dd></div>
                  <div><dt>Victims</dt><dd>{incident.victim_count}</dd></div>
                  <div><dt>Source</dt><dd>{incident.detection_source}</dd></div>
                  <div><dt>Reported</dt><dd>{new Date(incident.reported_at).toLocaleString()}</dd></div>
                  <div><dt>GPS coordinates</dt><dd>{incident.latitude !== null && incident.longitude !== null ? `${incident.latitude.toFixed(5)}, ${incident.longitude.toFixed(5)}` : "Not recorded"}</dd></div>
                  {incident.location_description ? (
                    <div><dt>Location</dt><dd>{incident.location_description}</dd></div>
                  ) : null}
                  {incident.auto_escalated_at ? (
                    <div><dt>Escalation</dt><dd>Automatically escalated after no response at {new Date(incident.auto_escalated_at).toLocaleString()}</dd></div>
                  ) : null}
                </dl>
                <h3>Victim &amp; emergency contact</h3>
                {incident.reporter ? (
                  <dl className="detail-list">
                    <div><dt>Victim name</dt><dd>{incident.reporter.full_name}</dd></div>
                    <div><dt>Victim phone</dt><dd>{incident.reporter.phone_number ?? "Not provided"}</dd></div>
                    <div><dt>Victim email</dt><dd>{incident.reporter.email}</dd></div>
                    <div><dt>Emergency contact</dt><dd>{incident.reporter.emergency_contact_name ?? "Not provided"}</dd></div>
                    <div><dt>Relationship</dt><dd>{incident.reporter.emergency_contact_relationship ?? "Not provided"}</dd></div>
                    <div><dt>Emergency phone</dt><dd>{incident.reporter.emergency_contact_phone ?? "Not provided"}</dd></div>
                  </dl>
                ) : (
                  <p className="inline-status">No reporter or emergency contact details recorded.</p>
                )}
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
                {!matching?.hospital_recommendations.length ? <p className="inline-status">No eligible hospital recommendations.</p> : null}
                {matchingError ? <p className="api-error" role="alert">{matchingError}</p> : null}
                {actorId !== null && incident.verification_status === "confirmed" ? (
                  <div className="candidate-card">
                    <div>
                      <strong>Manual hospital request</strong>
                      <span>Verified hospitals</span>
                    </div>
                    <label className="request-notes-field">
                      Dispatcher note for the selected request
                      <textarea
                        maxLength={2000}
                        value={requestNotes}
                        onChange={(event) => setRequestNotes(event.target.value)}
                        placeholder="Optional context for this hospital"
                      />
                    </label>
                    {eligibleManualHospitals.length > 0 ? (
                      <>
                        <label className="request-notes-field">
                          Select active, verified hospital
                          <select
                            value={
                              eligibleManualHospitals.some(
                                (h) => String(h.id) === manualHospitalId,
                              )
                                ? manualHospitalId
                                : String(eligibleManualHospitals[0].id)
                            }
                            onChange={(event) => setManualHospitalId(event.target.value)}
                          >
                            {eligibleManualHospitals.map((hospital) => (
                              <option key={hospital.id} value={hospital.id}>
                                {hospital.name}
                              </option>
                            ))}
                          </select>
                        </label>
                        <button
                          type="button"
                          onClick={() => {
                            const targetId = eligibleManualHospitals.some(
                              (h) => String(h.id) === manualHospitalId,
                            )
                              ? Number(manualHospitalId)
                              : eligibleManualHospitals[0].id;
                            void runAction(() =>
                              createHospitalRequest(incident.id, {
                                hospital_id: targetId,
                                ...(requestNotes.trim()
                                  ? { request_notes: requestNotes.trim() }
                                  : {}),
                              }),
                            );
                          }}
                        >
                          Send hospital request
                        </button>
                      </>
                    ) : (
                      <p className="inline-status">
                        {hospitals.some((h) => h.status === "active" && h.is_verified)
                          ? "All active, verified hospitals already have a request for this incident."
                          : "No active, verified hospitals are available. Verify a hospital in Hospital accounts first."}
                      </p>
                    )}
                  </div>
                ) : null}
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
                  <small>
                    {request.status.replace(/_/g, " ")}
                    {request.delivered_at ? " · acknowledged" : " · not acknowledged"}
                    {request.response_reason ? ` · ${request.response_reason}` : ""}
                    {request.information_request ? ` · ${request.information_request}` : ""}
                  </small>
                  {actorId !== null && request.status === "accepted" ? (
                    <button
                      type="button"
                      disabled={activeAssignment?.hospital_id !== null && activeAssignment?.hospital_id !== undefined}
                      onClick={() => {
                        void runAction(() =>
                          selectHospital(incident.id, {
                            hospital_id: request.hospital_id,
                            approved_by_user_id: actorId,
                          }),
                        );
                      }}
                    >
                      Select accepted hospital
                    </button>
                  ) : null}
                  {actorId !== null &&
                  ["pending", "information_requested"].includes(request.status) ? (
                    <button
                      className="secondary-action"
                      type="button"
                      onClick={() => {
                        void runAction(() => cancelHospitalRequest(incident.id, request.id));
                      }}
                    >
                      Cancel pending request
                    </button>
                  ) : null}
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
