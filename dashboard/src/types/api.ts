export interface HealthResponse {
  status: string;
}

export interface CurrentUser {
  id: number;
  full_name: string;
  email: string;
  role: "admin" | "dispatcher" | "operator" | "hospital";
  is_active: boolean;
  hospital_id: number | null;
}

export interface IncidentReporterInfo {
  full_name: string;
  phone_number: string | null;
  email: string;
  emergency_contact_name: string | null;
  emergency_contact_relationship: string | null;
  emergency_contact_phone: string | null;
}

export interface Incident {
  id: number;
  status: string;
  latitude: number | null;
  longitude: number | null;
  location_description: string | null;
  accident_type: string | null;
  victim_count: number;
  reported_at: string;
  detection_source: string;
  verification_status: string;
  verification_expires_at: string | null;
  verified_at: string | null;
  verification_expired_at: string | null;
  auto_escalated_at: string | null;
  cancelled_at: string | null;
  severity: string;
  notes: string | null;
  assigned_hospital_id?: number | null;
  assigned_hospital_name?: string | null;
  assigned_at?: string | null;
  response_stage?: HospitalResponseStage | null;
  response_stage_updated_at?: string | null;
  reporter?: IncidentReporterInfo | null;
  created_at: string;
  updated_at: string;
}

export interface IncidentListResponse {
  items: Incident[];
  total: number;
  limit: number;
  offset: number;
}

export interface VictimAssessment {
  id: number;
  incident_id: number;
  total_victim_count: number;
  conscious_victim_count: number;
  unconscious_victim_count: number;
  visible_injuries: string | null;
  observations: string | null;
  required_facilities: string[] | null;
  priority: string;
  status: string;
  assessed_at: string;
  summary: string | null;
}

export interface MatchingCandidate {
  id: number;
  name?: string;
  vehicle_number?: string;
  status: string;
  score: number;
  distance_km: number;
  road_distance_km?: number | null;
  estimated_travel_minutes?: number | null;
  estimated_route_data?: boolean;
  reasons: string[];
  warnings: string[];
}

export interface RescueMatchingResponse {
  incident_id: number;
  incident_status: string;
  assessment_id: number | null;
  ambulance_recommendations: MatchingCandidate[];
  hospital_recommendations: MatchingCandidate[];
  excluded_ambulances: Array<{ id: number; name: string; status: string | null; reasons: string[] }>;
  excluded_hospitals: Array<{ id: number; name: string; status: string | null; reasons: string[] }>;
  warnings: string[];
  disclaimer: string;
  generated_at: string;
}

export interface RescueAssignment {
  id: number;
  incident_id: number;
  ambulance_id: number;
  hospital_id: number | null;
  assigned_by_user_id: number | null;
  status: string;
  approved_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface HospitalCall {
  id: number;
  incident_id: number;
  hospital_id: number;
  status: string;
  notes: string | null;
  response_notes: string | null;
  approved_by_user_id: number | null;
  approved_at: string | null;
  initiated_at: string | null;
  answered_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface CoordinationEvent {
  id: number;
  incident_id: number;
  event_type: string;
  status: string | null;
  actor_user_id: number | null;
  details: Record<string, unknown> | null;
  created_at: string;
}

export interface CoordinationOverview {
  incident_id: number;
  assignments: RescueAssignment[];
  hospital_calls: HospitalCall[];
  timeline: CoordinationEvent[];
  hospital_requests: HospitalRequest[];
}

export interface Hospital {
  id: number;
  name: string;
  registration_license_id: string | null;
  address: string | null;
  city: string | null;
  state: string | null;
  postal_code: string | null;
  phone: string | null;
  emergency_department_phone: string | null;
  reported_ambulance_count: number | null;
  is_verified: boolean;
  latitude: number | null;
  longitude: number | null;
  facilities: string[] | null;
  emergency_department_status: "ready" | "limited" | "unavailable" | null;
  operational_data_updated_at: string | null;
  status: string;
}

export interface HospitalApplication {
  id: number;
  hospital_name: string;
  registration_license_id: string | null;
  address: string;
  city: string;
  state: string;
  postal_code: string;
  phone: string;
  emergency_department_phone: string;
  administrator_name: string;
  email: string;
  latitude: number | null;
  longitude: number | null;
  facilities: string[] | null;
  reported_ambulance_count: number;
  emergency_department_status: "ready" | "limited" | "unavailable" | null;
  status: "pending_verification" | "approved" | "rejected";
  reviewed_by_user_id: number | null;
  reviewed_at: string | null;
  review_note: string | null;
  created_at: string;
}

export interface HospitalAssessmentSummary {
  assessed_at: string;
  total_victim_count: number;
  conscious_victim_count: number;
  unconscious_victim_count: number;
  visible_injuries: string | null;
  observations: string | null;
  required_facilities: string[] | null;
  priority: string;
}

export interface HospitalRequestIncident {
  id: number;
  status: string;
  verification_status: string;
  severity: string;
  location_description: string | null;
  latitude: number | null;
  longitude: number | null;
  accident_type: string | null;
  victim_count: number;
  created_at: string;
  assessment: HospitalAssessmentSummary | null;
  reporter?: IncidentReporterInfo | null;
}

export interface HospitalRequest {
  id: number;
  incident_id: number;
  hospital_id: number;
  hospital_name: string;
  status: "pending" | "accepted" | "rejected" | "information_requested" | "expired" | "cancelled";
  request_notes: string | null;
  response_reason: string | null;
  information_request: string | null;
  delivered_at: string | null;
  responded_at: string | null;
  expires_at: string | null;
  created_at: string;
  assigned_ambulance: string | null;
  assignment_status: string | null;
  assignment_created_at: string | null;
  ambulance_location_updated_at: string | null;
  assigned_ambulance_latitude: number | null;
  assigned_ambulance_longitude: number | null;
  demo_tracking: boolean;
  distance_to_incident_km: number | null;
  incident: HospitalRequestIncident;
}

export interface HospitalAmbulance {
  id: number;
  vehicle_number: string;
  status: string;
  latitude: number | null;
  longitude: number | null;
  demo_tracking: boolean;
  location_updated_at: string | null;
}

export interface HospitalOperationsOverview {
  hospital: Hospital;
  requests: HospitalRequest[];
  pending_count: number;
  accepted_count: number;
  rejected_count: number;
  information_requested_count: number;
  cancelled_count: number;
  expired_count: number;
  currently_accepted_count: number;
  available_ambulances: HospitalAmbulance[];
}

export type HospitalResponseStage =
  | "accepted"
  | "ambulance_dispatched"
  | "reached_scene"
  | "patient_picked_up"
  | "reached_hospital"
  | "treatment_in_progress"
  | "resolved";

export interface HospitalMonitoringSummary {
  total_incidents: number;
  unassigned_incidents: number;
  assigned_to_me: number;
  assigned_to_others: number;
  ambulances_dispatched: number;
  resolved_incidents: number;
}

export interface SharedHospitalIncident {
  id: number;
  status: string;
  verification_status: string;
  severity: string;
  location_description: string | null;
  latitude: number | null;
  longitude: number | null;
  accident_type: string | null;
  victim_count: number;
  detection_source: string;
  reported_at: string;
  distance_km: number | null;
  assignment_status: "unassigned" | "assigned_to_me" | "assigned_to_other";
  assigned_hospital_id: number | null;
  assigned_hospital_name: string | null;
  assigned_at: string | null;
  response_stage: HospitalResponseStage | null;
  response_stage_updated_at: string | null;
  reporter: IncidentReporterInfo | null;
}

export interface HospitalMonitoringOverview {
  hospital_id: number;
  hospital_name: string;
  summary: HospitalMonitoringSummary;
  incidents: SharedHospitalIncident[];
}

