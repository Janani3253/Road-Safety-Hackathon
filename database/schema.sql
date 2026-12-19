-- Supabase PostgreSQL schema. Alembic migrations are the source of truth.
-- Apply the schema with: python -m alembic upgrade head (from backend/).

CREATE TABLE users (
  id BIGSERIAL PRIMARY KEY,
  full_name VARCHAR(150) NOT NULL,
  email VARCHAR(255) NOT NULL,
  phone_number VARCHAR(20),
  emergency_contact_name VARCHAR(150),
  emergency_contact_phone VARCHAR(20),
  emergency_contact_consent BOOLEAN NOT NULL DEFAULT FALSE,
  password_hash VARCHAR(255) NOT NULL,
  role VARCHAR(40) NOT NULL DEFAULT 'operator',
  hospital_id BIGINT,
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT uq_users_email UNIQUE (email),
  CONSTRAINT ck_users_role CHECK (
    role IN ('admin', 'dispatcher', 'operator', 'hospital')
  ),
  CONSTRAINT ck_users_hospital_link CHECK (
    (role = 'hospital' AND hospital_id IS NOT NULL) OR
    (role != 'hospital' AND hospital_id IS NULL)
  )
);

CREATE TABLE hospitals (
  id BIGSERIAL PRIMARY KEY,
  name VARCHAR(180) NOT NULL,
  registration_license_id VARCHAR(100),
  address VARCHAR(500),
  city VARCHAR(100),
  state VARCHAR(100),
  postal_code VARCHAR(20),
  phone VARCHAR(30),
  emergency_department_phone VARCHAR(30),
  reported_ambulance_count INTEGER,
  is_verified BOOLEAN NOT NULL DEFAULT FALSE,
  latitude NUMERIC(10, 7),
  longitude NUMERIC(10, 7),
  facilities JSON,
  emergency_department_status VARCHAR(20),
  operational_data_updated_at TIMESTAMPTZ,
  status VARCHAR(30) NOT NULL DEFAULT 'active',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT ck_hospitals_coordinate_pair CHECK (
    (latitude IS NULL AND longitude IS NULL) OR
    (latitude IS NOT NULL AND longitude IS NOT NULL)
  ),
  CONSTRAINT ck_hospitals_latitude CHECK (
    latitude IS NULL OR latitude BETWEEN -90 AND 90
  ),
  CONSTRAINT ck_hospitals_longitude CHECK (
    longitude IS NULL OR longitude BETWEEN -180 AND 180
  ),
  CONSTRAINT ck_hospitals_emergency_department_status CHECK (
    emergency_department_status IS NULL OR
    emergency_department_status IN ('ready', 'limited', 'unavailable')
  )
);
CREATE INDEX idx_hospitals_status ON hospitals (status);
ALTER TABLE users
  ADD CONSTRAINT fk_users_hospital_id_hospitals
  FOREIGN KEY (hospital_id) REFERENCES hospitals (id) ON DELETE RESTRICT;

CREATE TABLE incidents (
  id BIGSERIAL PRIMARY KEY,
  reported_by_user_id BIGINT,
  client_request_id VARCHAR(100),
  status VARCHAR(30) NOT NULL DEFAULT 'verification_pending',
  location_description VARCHAR(500),
  latitude NUMERIC(10, 7),
  longitude NUMERIC(10, 7),
  accident_type VARCHAR(80),
  victim_count INTEGER NOT NULL DEFAULT 0,
  reported_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  detection_source VARCHAR(30) NOT NULL DEFAULT 'manual_report',
  verification_status VARCHAR(20) NOT NULL DEFAULT 'pending',
  verification_expires_at TIMESTAMPTZ,
  verified_at TIMESTAMPTZ,
  verification_expired_at TIMESTAMPTZ,
  auto_escalated_at TIMESTAMPTZ,
  cancelled_at TIMESTAMPTZ,
  severity VARCHAR(20) NOT NULL DEFAULT 'medium',
  notes TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT ck_incidents_status CHECK (
    status IN (
      'reported', 'verification_pending', 'verified', 'assessment_completed',
      'ambulance_assigned', 'hospital_assigned', 'rescue_in_progress',
      'completed', 'cancelled'
    )
  ),
  CONSTRAINT ck_incidents_verification_status CHECK (
    verification_status IN ('pending', 'confirmed', 'cancelled', 'expired')
  ),
  CONSTRAINT ck_incidents_detection_source CHECK (
    detection_source IN ('manual_report', 'mobile_sensor')
  ),
  CONSTRAINT ck_incidents_severity CHECK (
    severity IN ('low', 'medium', 'high', 'critical')
  ),
  CONSTRAINT ck_incidents_victim_count CHECK (victim_count >= 0),
  CONSTRAINT ck_incidents_latitude CHECK (
    latitude IS NULL OR latitude BETWEEN -90 AND 90
  ),
  CONSTRAINT ck_incidents_longitude CHECK (
    longitude IS NULL OR longitude BETWEEN -180 AND 180
  ),
  CONSTRAINT fk_incidents_reported_by_user_id_users
    FOREIGN KEY (reported_by_user_id) REFERENCES users (id) ON DELETE SET NULL,
  CONSTRAINT uq_incidents_reporter_client_request_id
    UNIQUE (reported_by_user_id, client_request_id)
);

CREATE INDEX idx_incidents_status_created ON incidents (status, created_at);
CREATE INDEX idx_incidents_severity_created ON incidents (severity, created_at);
CREATE INDEX idx_incidents_verification_status ON incidents (verification_status);
CREATE INDEX idx_incidents_verification_deadline
  ON incidents (status, verification_status, verification_expires_at);
CREATE INDEX idx_incidents_reported_by_user_id ON incidents (reported_by_user_id);

CREATE TABLE ambulances (
  id BIGSERIAL PRIMARY KEY,
  vehicle_number VARCHAR(30) NOT NULL,
  hospital_id BIGINT,
  status VARCHAR(30) NOT NULL DEFAULT 'available',
  latitude NUMERIC(10, 7),
  longitude NUMERIC(10, 7),
  location_updated_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT uq_ambulances_vehicle_number UNIQUE (vehicle_number),
  CONSTRAINT fk_ambulances_hospital FOREIGN KEY (hospital_id) REFERENCES hospitals (id),
  CONSTRAINT ck_ambulances_coordinate_pair CHECK (
    (latitude IS NULL AND longitude IS NULL) OR
    (latitude IS NOT NULL AND longitude IS NOT NULL)
  ),
  CONSTRAINT ck_ambulances_latitude CHECK (
    latitude IS NULL OR latitude BETWEEN -90 AND 90
  ),
  CONSTRAINT ck_ambulances_longitude CHECK (
    longitude IS NULL OR longitude BETWEEN -180 AND 180
  )
);
CREATE INDEX idx_ambulances_status ON ambulances (status);

CREATE TABLE victim_assessments (
  id BIGSERIAL PRIMARY KEY,
  incident_id BIGINT NOT NULL,
  assessed_by_user_id BIGINT,
  total_victim_count INTEGER NOT NULL DEFAULT 0,
  conscious_victim_count INTEGER NOT NULL DEFAULT 0,
  unconscious_victim_count INTEGER NOT NULL DEFAULT 0,
  visible_injuries TEXT,
  observations TEXT,
  required_facilities JSON,
  assessed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  priority VARCHAR(20) NOT NULL DEFAULT 'medium',
  status VARCHAR(30) NOT NULL DEFAULT 'pending',
  summary TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT fk_victim_assessments_incident FOREIGN KEY (incident_id) REFERENCES incidents (id),
  CONSTRAINT fk_victim_assessments_user FOREIGN KEY (assessed_by_user_id) REFERENCES users (id),
  CONSTRAINT ck_victim_assessments_total_nonnegative CHECK (total_victim_count >= 0),
  CONSTRAINT ck_victim_assessments_conscious_nonnegative CHECK (conscious_victim_count >= 0),
  CONSTRAINT ck_victim_assessments_unconscious_nonnegative CHECK (unconscious_victim_count >= 0),
  CONSTRAINT ck_victim_assessments_counts_within_total CHECK (
    conscious_victim_count + unconscious_victim_count <= total_victim_count
  ),
  CONSTRAINT ck_victim_assessments_priority CHECK (
    priority IN ('low', 'medium', 'high', 'critical')
  )
);

CREATE INDEX idx_victim_assessments_incident ON victim_assessments (incident_id);
CREATE INDEX idx_victim_assessments_assessed_at ON victim_assessments (assessed_at);

CREATE TABLE hospital_calls (
  id BIGSERIAL PRIMARY KEY,
  incident_id BIGINT NOT NULL,
  hospital_id BIGINT NOT NULL,
  status VARCHAR(30) NOT NULL DEFAULT 'pending',
  notes TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT fk_hospital_calls_incident FOREIGN KEY (incident_id) REFERENCES incidents (id),
  CONSTRAINT fk_hospital_calls_hospital FOREIGN KEY (hospital_id) REFERENCES hospitals (id)
);

CREATE INDEX idx_hospital_calls_incident ON hospital_calls (incident_id);
CREATE INDEX idx_hospital_calls_hospital ON hospital_calls (hospital_id);

CREATE TABLE rescue_assignments (
  id BIGSERIAL PRIMARY KEY,
  incident_id BIGINT NOT NULL,
  ambulance_id BIGINT NOT NULL,
  assigned_by_user_id BIGINT,
  status VARCHAR(30) NOT NULL DEFAULT 'assigned',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT fk_rescue_assignments_incident FOREIGN KEY (incident_id) REFERENCES incidents (id),
  CONSTRAINT fk_rescue_assignments_ambulance FOREIGN KEY (ambulance_id) REFERENCES ambulances (id),
  CONSTRAINT fk_rescue_assignments_user FOREIGN KEY (assigned_by_user_id) REFERENCES users (id)
);

CREATE INDEX idx_rescue_assignments_incident ON rescue_assignments (incident_id);
CREATE INDEX idx_rescue_assignments_ambulance ON rescue_assignments (ambulance_id);

CREATE TABLE hospital_requests (
  id BIGSERIAL PRIMARY KEY,
  incident_id BIGINT NOT NULL,
  hospital_id BIGINT NOT NULL,
  requested_by_user_id BIGINT,
  responded_by_user_id BIGINT,
  delivered_by_user_id BIGINT,
  status VARCHAR(30) NOT NULL DEFAULT 'pending',
  request_notes TEXT,
  response_reason TEXT,
  information_request TEXT,
  delivered_at TIMESTAMPTZ,
  responded_at TIMESTAMPTZ,
  expires_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT ck_hospital_requests_status CHECK (
    status IN (
      'pending', 'accepted', 'rejected', 'information_requested',
      'expired', 'cancelled'
    )
  ),
  CONSTRAINT uq_hospital_requests_incident_hospital
    UNIQUE (incident_id, hospital_id),
  CONSTRAINT fk_hospital_requests_incident_id_incidents
    FOREIGN KEY (incident_id) REFERENCES incidents (id) ON DELETE RESTRICT,
  CONSTRAINT fk_hospital_requests_hospital_id_hospitals
    FOREIGN KEY (hospital_id) REFERENCES hospitals (id) ON DELETE RESTRICT,
  CONSTRAINT fk_hospital_requests_requested_by_user_id_users
    FOREIGN KEY (requested_by_user_id) REFERENCES users (id) ON DELETE SET NULL,
  CONSTRAINT fk_hospital_requests_responded_by_user_id_users
    FOREIGN KEY (responded_by_user_id) REFERENCES users (id) ON DELETE SET NULL,
  CONSTRAINT fk_hospital_requests_delivered_by_user_id_users
    FOREIGN KEY (delivered_by_user_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX idx_hospital_requests_hospital_status
  ON hospital_requests (hospital_id, status, created_at);
CREATE INDEX idx_hospital_requests_incident_status
  ON hospital_requests (incident_id, status);

CREATE TABLE hospital_applications (
  id BIGSERIAL PRIMARY KEY,
  hospital_name VARCHAR(180) NOT NULL,
  registration_license_id VARCHAR(100),
  address VARCHAR(500) NOT NULL,
  city VARCHAR(100) NOT NULL,
  state VARCHAR(100) NOT NULL,
  postal_code VARCHAR(20) NOT NULL,
  phone VARCHAR(30) NOT NULL,
  emergency_department_phone VARCHAR(30) NOT NULL,
  administrator_name VARCHAR(150) NOT NULL,
  email VARCHAR(255) NOT NULL,
  password_hash VARCHAR(255),
  latitude NUMERIC(10, 7),
  longitude NUMERIC(10, 7),
  facilities JSON,
  reported_ambulance_count INTEGER NOT NULL DEFAULT 0,
  emergency_department_status VARCHAR(20),
  status VARCHAR(30) NOT NULL DEFAULT 'pending_verification',
  reviewed_by_user_id BIGINT,
  reviewed_at TIMESTAMPTZ,
  review_note TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT uq_hospital_applications_email UNIQUE (email),
  CONSTRAINT ck_hospital_applications_status CHECK (
    status IN ('pending_verification', 'approved', 'rejected')
  ),
  CONSTRAINT ck_hospital_applications_coordinate_pair CHECK (
    (latitude IS NULL AND longitude IS NULL) OR
    (latitude IS NOT NULL AND longitude IS NOT NULL)
  ),
  CONSTRAINT ck_hospital_applications_latitude CHECK (
    latitude IS NULL OR latitude BETWEEN -90 AND 90
  ),
  CONSTRAINT ck_hospital_applications_longitude CHECK (
    longitude IS NULL OR longitude BETWEEN -180 AND 180
  ),
  CONSTRAINT ck_hospital_applications_ambulance_count CHECK (
    reported_ambulance_count >= 0
  ),
  CONSTRAINT ck_hospital_applications_emergency_status CHECK (
    emergency_department_status IS NULL OR
    emergency_department_status IN ('ready', 'limited', 'unavailable')
  ),
  CONSTRAINT ck_hospital_applications_resolved_password CHECK (
    status = 'pending_verification' OR password_hash IS NULL
  ),
  CONSTRAINT fk_hospital_applications_reviewer_users
    FOREIGN KEY (reviewed_by_user_id) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX idx_hospital_applications_status_created
  ON hospital_applications (status, created_at);

CREATE TABLE sms_deliveries (
  id BIGSERIAL PRIMARY KEY,
  incident_id BIGINT NOT NULL,
  contact_user_id BIGINT,
  provider VARCHAR(30) NOT NULL DEFAULT 'mock',
  provider_message_id VARCHAR(80),
  status VARCHAR(30) NOT NULL DEFAULT 'queued',
  attempt_count BIGINT NOT NULL DEFAULT 0,
  last_error_code VARCHAR(80),
  claimed_at TIMESTAMPTZ,
  submitted_at TIMESTAMPTZ,
  delivered_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT ck_sms_deliveries_status CHECK (
    status IN (
      'queued', 'sending', 'submitted', 'delivered', 'failed', 'undelivered',
      'suppressed_no_consent', 'suppressed_no_contact', 'not_configured', 'unknown'
    )
  ),
  CONSTRAINT uq_sms_deliveries_incident_contact UNIQUE (incident_id, contact_user_id),
  CONSTRAINT uq_sms_deliveries_provider_message_id UNIQUE (provider_message_id),
  CONSTRAINT fk_sms_deliveries_incident_id_incidents
    FOREIGN KEY (incident_id) REFERENCES incidents (id) ON DELETE RESTRICT,
  CONSTRAINT fk_sms_deliveries_contact_user_id_users
    FOREIGN KEY (contact_user_id) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX idx_sms_deliveries_status_created
  ON sms_deliveries (status, created_at);
