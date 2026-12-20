import type {
  CoordinationOverview,
  HealthResponse,
  Incident,
  IncidentListResponse,
  CurrentUser,
  RescueAssignment,
  RescueMatchingResponse,
  VictimAssessment,
  HospitalCall,
  Hospital,
  HospitalApplication,
  HospitalAmbulance,
  HospitalMonitoringOverview,
  HospitalOperationsOverview,
  HospitalRequest,
  HospitalResponseStage,
  SharedHospitalIncident,
} from "../types/api";

export const apiBaseUrl = (import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000")
  .replace(/\/+$/, "");

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

export async function fetchHealth(): Promise<HealthResponse> {
  const response = await fetch(`${apiBaseUrl}/health`);
  if (!response.ok) {
    throw new Error(`Backend health check failed (${response.status})`);
  }
  return response.json() as Promise<HealthResponse>;
}

export async function fetchCurrentUser(token: string): Promise<CurrentUser> {
  const response = await fetch(`${apiBaseUrl}/api/v1/auth/me`, {
    headers: { authorization: `Bearer ${token}` },
  });
  if (!response.ok) {
    throw new ApiError(
      `Session validation failed (${response.status})`,
      response.status,
    );
  }
  return response.json() as Promise<CurrentUser>;
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const token =
    typeof localStorage !== "undefined"
      ? localStorage.getItem("rescuelpulse_access_token")
      : null;
  const response = await fetch(`${apiBaseUrl}${path}`, {
    ...init,
    headers: {
      ...(init?.body ? { "content-type": "application/json" } : {}),
      ...(token ? { authorization: `Bearer ${token}` } : {}),
      ...init?.headers,
    },
  });
  if (!response.ok) {
    const detail = await response.text();
    if (response.status === 401 && typeof window !== "undefined") {
      window.dispatchEvent(new Event("rescuelpulse:auth-expired"));
    }
    throw new ApiError(
      `API ${response.status}: ${detail || response.statusText}`,
      response.status,
    );
  }
  return response.json() as Promise<T>;
}

export function fetchIncidents(limit = 100, offset = 0) {
  return requestJson<IncidentListResponse>(
    `/api/v1/incidents?limit=${limit}&offset=${offset}`,
  );
}

export function fetchIncident(id: number) {
  return requestJson<Incident>(`/api/v1/incidents/${id}`);
}

export function fetchAssessments(id: number) {
  return requestJson<VictimAssessment[]>(`/api/v1/incidents/${id}/assessments`);
}

export function fetchRescueMatching(id: number) {
  return requestJson<RescueMatchingResponse>(
    `/api/v1/incidents/${id}/rescue-recommendations`,
  );
}

export function fetchCoordination(id: number) {
  return requestJson<CoordinationOverview>(
    `/api/v1/incidents/${id}/coordination`,
  );
}

export function assignAmbulance(
  incidentId: number,
  payload: { ambulance_id: number; approved_by_user_id: number; notes?: string },
) {
  return requestJson<RescueAssignment>(
    `/api/v1/incidents/${incidentId}/ambulance-assignments`,
    { method: "POST", body: JSON.stringify(payload) },
  );
}

export function selectHospital(
  incidentId: number,
  payload: { hospital_id: number; approved_by_user_id: number; notes?: string },
) {
  return requestJson<RescueAssignment>(
    `/api/v1/incidents/${incidentId}/hospital-selection`,
    { method: "POST", body: JSON.stringify(payload) },
  );
}

export function mockHospitalCall(
  incidentId: number,
  payload: { hospital_id: number; approved_by_user_id: number; notes?: string },
) {
  return requestJson<HospitalCall>(
    `/api/v1/incidents/${incidentId}/hospital-calls`,
    { method: "POST", body: JSON.stringify(payload) },
  );
}

export function updateRescueProgress(
  incidentId: number,
  assignmentId: number,
  payload: { status: string; approved_by_user_id: number; notes?: string },
) {
  return requestJson<RescueAssignment>(
    `/api/v1/incidents/${incidentId}/rescue-progress/${assignmentId}`,
    { method: "PATCH", body: JSON.stringify(payload) },
  );
}

export function createHospitalRequest(
  incidentId: number,
  payload: { hospital_id: number; request_notes?: string; expires_at?: string },
) {
  return requestJson<HospitalRequest>(
    `/api/v1/incidents/${incidentId}/hospital-requests`,
    { method: "POST", body: JSON.stringify(payload) },
  );
}

export function cancelHospitalRequest(incidentId: number, requestId: number) {
  return requestJson<HospitalRequest>(
    `/api/v1/incidents/${incidentId}/hospital-requests/${requestId}/cancel`,
    { method: "POST" },
  );
}

export function fetchHospitals() {
  return requestJson<Hospital[]>("/api/v1/hospitals");
}

export function setHospitalVerification(hospitalId: number, isVerified: boolean) {
  return requestJson<Hospital>(`/api/v1/hospitals/${hospitalId}/verification`, {
    method: "PATCH",
    body: JSON.stringify({ is_verified: isVerified }),
  });
}

export function createHospitalAccount(
  hospitalId: number,
  payload: { full_name: string; email: string; password: string },
) {
  return requestJson<{
    id: number;
    full_name: string;
    email: string;
    role: "hospital";
    is_active: boolean;
    hospital_id: number;
  }>(`/api/v1/hospitals/${hospitalId}/users`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchHospitalApplications(status?: HospitalApplication["status"]) {
  const query = status ? `?status=${encodeURIComponent(status)}` : "";
  return requestJson<HospitalApplication[]>(`/api/v1/hospitals/applications${query}`);
}

export function approveHospitalApplication(applicationId: number) {
  return requestJson<{
    id: number;
    full_name: string;
    email: string;
    role: "hospital";
    is_active: boolean;
    hospital_id: number;
  }>(`/api/v1/hospitals/applications/${applicationId}/approve`, {
    method: "POST",
  });
}

export function rejectHospitalApplication(
  applicationId: number,
  reviewNote: string,
) {
  return requestJson<HospitalApplication>(
    `/api/v1/hospitals/applications/${applicationId}/reject`,
    {
      method: "POST",
      body: JSON.stringify({ review_note: reviewNote }),
    },
  );
}

export function fetchHospitalOperations() {
  return requestJson<HospitalOperationsOverview>("/api/v1/hospitals/me/requests");
}

export function updateHospitalOperations(payload: {
  emergency_department_status: "ready" | "limited" | "unavailable" | null;
  facilities: string[];
}) {
  return requestJson<Hospital>("/api/v1/hospitals/me/operations", {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function createDemoAmbulance(payload: {
  vehicle_number: string;
  latitude: number;
  longitude: number;
}) {
  return requestJson<HospitalAmbulance>("/api/v1/hospitals/me/demo-ambulances", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function acknowledgeHospitalRequest(requestId: number) {
  return requestJson<HospitalRequest>(
    `/api/v1/hospitals/me/requests/${requestId}/acknowledge`,
    { method: "POST" },
  );
}

export function respondToHospitalRequest(
  requestId: number,
  payload: {
    decision: "accepted" | "rejected" | "information_requested";
    response_reason?: string;
    information_request?: string;
  },
) {
  return requestJson<HospitalRequest>(
    `/api/v1/hospitals/me/requests/${requestId}/response`,
    { method: "POST", body: JSON.stringify(payload) },
  );
}

export function advanceDemoTracking(requestId: number) {
  return requestJson<HospitalRequest>(
    `/api/v1/hospitals/me/requests/${requestId}/demo-tracking/step`,
    { method: "POST" },
  );
}

export function assignHospitalAmbulance(requestId: number, ambulanceId: number) {
  return requestJson<HospitalRequest>(
    `/api/v1/hospitals/me/requests/${requestId}/ambulance`,
    {
      method: "POST",
      body: JSON.stringify({ ambulance_id: ambulanceId }),
    },
  );
}

export function fetchHospitalMonitoring() {
  return requestJson<HospitalMonitoringOverview>("/api/v1/hospitals/me/monitoring");
}

export function acceptSharedIncident(incidentId: number) {
  return requestJson<SharedHospitalIncident>(
    `/api/v1/hospitals/me/monitoring/${incidentId}/accept`,
    { method: "POST" },
  );
}

export function updateSharedIncidentStage(
  incidentId: number,
  stage: HospitalResponseStage,
  notes?: string,
) {
  return requestJson<SharedHospitalIncident>(
    `/api/v1/hospitals/me/monitoring/${incidentId}/stage`,
    {
      method: "PATCH",
      body: JSON.stringify({ stage, ...(notes ? { notes } : {}) }),
    },
  );
}

export function releaseSharedIncident(incidentId: number, reason: string) {
  return requestJson<SharedHospitalIncident>(
    `/api/v1/hospitals/me/monitoring/${incidentId}/release`,
    {
      method: "POST",
      body: JSON.stringify({ reason }),
    },
  );
}

