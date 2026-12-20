import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import {
  approveHospitalApplication,
  createHospitalAccount,
  fetchHospitalApplications,
  fetchHospitals,
  rejectHospitalApplication,
  setHospitalVerification,
} from "../services/api";
import type { Hospital, HospitalApplication } from "../types/api";

type StatusFilter = "all" | HospitalApplication["status"];

const STATUS_LABELS: Record<HospitalApplication["status"], string> = {
  pending_verification: "Pending Verification",
  approved: "Approved",
  rejected: "Rejected",
};

const STATUS_BADGE_CLASS: Record<HospitalApplication["status"], string> = {
  pending_verification: "pending",
  approved: "accepted",
  rejected: "rejected",
};

export function HospitalAccountsPage() {
  const [hospitals, setHospitals] = useState<Hospital[]>([]);
  const [applications, setApplications] = useState<HospitalApplication[]>([]);
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");
  const [detailTarget, setDetailTarget] = useState<HospitalApplication | null>(null);
  const [rejectTarget, setRejectTarget] = useState<HospitalApplication | null>(null);
  const [reviewNote, setReviewNote] = useState("");
  const [hospitalId, setHospitalId] = useState("");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const activeHospitals = hospitals.filter((hospital) => hospital.status === "active");
  const filteredApplications =
    statusFilter === "all"
      ? applications
      : applications.filter((application) => application.status === statusFilter);

  const counts = {
    all: applications.length,
    pending_verification: applications.filter((a) => a.status === "pending_verification").length,
    approved: applications.filter((a) => a.status === "approved").length,
    rejected: applications.filter((a) => a.status === "rejected").length,
  };

  async function refreshAll() {
    const [items, allApplications] = await Promise.all([
      fetchHospitals(),
      fetchHospitalApplications(),
    ]);
    setHospitals(items);
    setApplications(allApplications);
    const firstActiveHospital = items.find((hospital) => hospital.status === "active");
    setHospitalId((current) => current || (firstActiveHospital ? String(firstActiveHospital.id) : ""));
  }

  useEffect(() => {
    void refreshAll().catch((caught: unknown) => {
      setError(caught instanceof Error ? caught.message : "Could not load hospital data.");
    });
  }, []);

  async function handleApprove(application: HospitalApplication) {
    setBusy(true);
    setError("");
    setSuccess("");
    try {
      const account = await approveHospitalApplication(application.id);
      setSuccess(`Application approved. Hospital account ${account.email} is active.`);
      setApplications((current) =>
        current.map((item) =>
          item.id === application.id ? { ...item, status: "approved" } : item,
        ),
      );
      if (detailTarget?.id === application.id) {
        setDetailTarget((current) => (current ? { ...current, status: "approved" } : null));
      }
      setHospitals(await fetchHospitals());
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not approve the application.");
    } finally {
      setBusy(false);
    }
  }

  function openRejectDialog(application: HospitalApplication) {
    setError("");
    setReviewNote("");
    setRejectTarget(application);
  }

  async function confirmReject(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!rejectTarget) return;
    const trimmed = reviewNote.trim();
    if (trimmed.length < 3) {
      setError("Enter a rejection reason (at least 3 characters).");
      return;
    }
    setBusy(true);
    setError("");
    setSuccess("");
    try {
      const updated = await rejectHospitalApplication(rejectTarget.id, trimmed);
      setApplications((current) =>
        current.map((item) => (item.id === updated.id ? updated : item)),
      );
      if (detailTarget?.id === updated.id) {
        setDetailTarget(updated);
      }
      setSuccess(`Application for ${updated.hospital_name} was rejected.`);
      setRejectTarget(null);
      setReviewNote("");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not reject the application.");
    } finally {
      setBusy(false);
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!hospitalId) return;
    setBusy(true);
    setError("");
    setSuccess("");
    try {
      const account = await createHospitalAccount(Number(hospitalId), {
        full_name: fullName.trim(),
        email: email.trim(),
        password,
      });
      const hospital = hospitals.find((item) => item.id === account.hospital_id);
      setSuccess(
        `Hospital account created for ${account.email}${hospital ? ` at ${hospital.name}` : ""}.`,
      );
      setFullName("");
      setEmail("");
      setPassword("");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not create hospital account.");
    } finally {
      setBusy(false);
    }
  }

  async function toggleHospitalVerification(hospital: Hospital) {
    setBusy(true);
    setError("");
    setSuccess("");
    try {
      const updated = await setHospitalVerification(hospital.id, !hospital.is_verified);
      setHospitals((items) => items.map((item) => (item.id === updated.id ? updated : item)));
      setSuccess(
        updated.is_verified
          ? `${updated.name} is enabled for verified-hospital matching.`
          : `${updated.name} is excluded from automatic matching.`,
      );
    } catch (caught) {
      setError(
        caught instanceof Error ? caught.message : "Could not update hospital verification.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="hospital-account-workspace">
      <section className="panel hospital-account-panel">
        <div className="panel-heading">
          <div>
            <h2>Hospital applications</h2>
            <p>Review pending, approved, and rejected hospital onboarding applications.</p>
          </div>
          <button
            className="secondary-button"
            type="button"
            disabled={busy}
            onClick={() => {
              setBusy(true);
              void refreshAll()
                .then(() => setError(""))
                .catch((caught: unknown) =>
                  setError(
                    caught instanceof Error
                      ? caught.message
                      : "Could not refresh applications.",
                  ),
                )
                .finally(() => setBusy(false));
            }}
          >
            Refresh
          </button>
        </div>

        <div className="notice-banner">
          <span className="notice-icon" aria-hidden="true">i</span>
          <span>
            Submitted license, readiness, facilities, location, and ambulance counts are
            applicant-provided. Verify the organization before approval; approval creates an
            account but does not enable automatic matching.
          </span>
        </div>

        {error ? <div className="api-error" role="alert">{error}</div> : null}
        {success ? <div className="hospital-success" role="status">{success}</div> : null}

        <div className="filter-tabs" role="tablist" aria-label="Filter applications by status">
          {(
            [
              ["all", `All (${counts.all})`],
              ["pending_verification", `Pending Verification (${counts.pending_verification})`],
              ["approved", `Approved (${counts.approved})`],
              ["rejected", `Rejected (${counts.rejected})`],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              role="tab"
              aria-selected={statusFilter === key}
              className={`filter-tab${statusFilter === key ? " active" : ""}`}
              onClick={() => setStatusFilter(key)}
            >
              {label}
            </button>
          ))}
        </div>

        {filteredApplications.length === 0 ? (
          <p className="inline-status">No hospital applications match the selected status.</p>
        ) : (
          <div className="table-scroll">
            <table className="applications-table">
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Hospital</th>
                  <th>Administrator</th>
                  <th>Status</th>
                  <th>Submitted</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {filteredApplications.map((application) => (
                  <tr key={application.id}>
                    <td>#{application.id}</td>
                    <td>
                      <strong>{application.hospital_name}</strong>
                      <span className="table-subtext">
                        {application.city}, {application.state} {application.postal_code}
                      </span>
                      {application.status === "rejected" && application.review_note ? (
                        <div className="rejection-note-inline">
                          <strong>Rejection reason:</strong> {application.review_note}
                        </div>
                      ) : null}
                    </td>
                    <td>
                      <strong>{application.administrator_name}</strong>
                      <span className="table-subtext">{application.email}</span>
                    </td>
                    <td>
                      <span
                        className={`request-status request-status--${STATUS_BADGE_CLASS[application.status]}`}
                      >
                        {STATUS_LABELS[application.status]}
                      </span>
                    </td>
                    <td>{new Date(application.created_at).toLocaleString()}</td>
                    <td>
                      <div className="table-actions">
                        <button
                          className="secondary-button"
                          type="button"
                          onClick={() => setDetailTarget(application)}
                        >
                          View Details
                        </button>
                        {application.status === "pending_verification" ? (
                          <>
                            <button
                              className="primary-button"
                              type="button"
                              disabled={busy}
                              onClick={() => void handleApprove(application)}
                            >
                              Approve
                            </button>
                            <button
                              className="danger-button"
                              type="button"
                              disabled={busy}
                              onClick={() => openRejectDialog(application)}
                            >
                              Reject
                            </button>
                          </>
                        ) : null}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {detailTarget ? (
        <div
          className="modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-labelledby="application-details-title"
        >
          <div className="modal-card">
            <div className="modal-header">
              <div>
                <p className="eyebrow">APPLICATION #{detailTarget.id}</p>
                <h3 id="application-details-title">{detailTarget.hospital_name}</h3>
              </div>
              <span
                className={`request-status request-status--${STATUS_BADGE_CLASS[detailTarget.status]}`}
              >
                {STATUS_LABELS[detailTarget.status]}
              </span>
            </div>
            <dl className="detail-list">
              <div>
                <dt>License / registration</dt>
                <dd>{detailTarget.registration_license_id ?? "Not provided"}</dd>
              </div>
              <div>
                <dt>Address</dt>
                <dd>
                  {detailTarget.address}, {detailTarget.city}, {detailTarget.state}{" "}
                  {detailTarget.postal_code}
                </dd>
              </div>
              <div>
                <dt>Contact</dt>
                <dd>
                  {detailTarget.phone} · Emergency: {detailTarget.emergency_department_phone}
                </dd>
              </div>
              <div>
                <dt>Administrator</dt>
                <dd>
                  {detailTarget.administrator_name} · {detailTarget.email}
                </dd>
              </div>
              <div>
                <dt>Applicant-reported ambulances</dt>
                <dd>{detailTarget.reported_ambulance_count}</dd>
              </div>
              <div>
                <dt>Applicant-reported readiness</dt>
                <dd>{detailTarget.emergency_department_status ?? "Not reported"}</dd>
              </div>
              <div>
                <dt>Facilities</dt>
                <dd>{detailTarget.facilities?.join(", ") || "Not reported"}</dd>
              </div>
              <div>
                <dt>Coordinates</dt>
                <dd>
                  {detailTarget.latitude == null || detailTarget.longitude == null
                    ? "Not provided"
                    : `${detailTarget.latitude}, ${detailTarget.longitude}`}
                </dd>
              </div>
              {detailTarget.reviewed_at ? (
                <div>
                  <dt>Reviewed at</dt>
                  <dd>{new Date(detailTarget.reviewed_at).toLocaleString()}</dd>
                </div>
              ) : null}
              {detailTarget.review_note ? (
                <div>
                  <dt>Rejection reason</dt>
                  <dd>{detailTarget.review_note}</dd>
                </div>
              ) : null}
            </dl>
            <div className="modal-actions">
              {detailTarget.status === "pending_verification" ? (
                <>
                  <button
                    className="primary-button"
                    type="button"
                    disabled={busy}
                    onClick={() => void handleApprove(detailTarget)}
                  >
                    Approve
                  </button>
                  <button
                    className="danger-button"
                    type="button"
                    disabled={busy}
                    onClick={() => {
                      const target = detailTarget;
                      setDetailTarget(null);
                      openRejectDialog(target);
                    }}
                  >
                    Reject
                  </button>
                </>
              ) : null}
              <button
                className="secondary-button"
                type="button"
                onClick={() => setDetailTarget(null)}
              >
                Close
              </button>
            </div>
          </div>
        </div>
      ) : null}

      {rejectTarget ? (
        <div
          className="modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-labelledby="reject-application-title"
        >
          <form className="modal-card" onSubmit={(event) => void confirmReject(event)}>
            <div className="modal-header">
              <div>
                <p className="eyebrow">REJECT APPLICATION #{rejectTarget.id}</p>
                <h3 id="reject-application-title">
                  Reject {rejectTarget.hospital_name}?
                </h3>
              </div>
            </div>
            <p className="inline-status">
              No hospital or user account will be created. The rejection reason will be saved
              for audit and review.
            </p>
            <label className="application-review-note">
              Rejection reason (required)
              <textarea
                required
                minLength={3}
                maxLength={2000}
                placeholder="Enter the reason for rejecting this hospital application..."
                value={reviewNote}
                onChange={(event) => setReviewNote(event.target.value)}
              />
            </label>
            <div className="modal-actions">
              <button
                className="secondary-button"
                type="button"
                disabled={busy}
                onClick={() => {
                  setRejectTarget(null);
                  setReviewNote("");
                }}
              >
                Cancel
              </button>
              <button
                className="danger-button"
                type="submit"
                disabled={busy || reviewNote.trim().length < 3}
              >
                {busy ? "Rejecting…" : "Confirm rejection"}
              </button>
            </div>
          </form>
        </div>
      ) : null}

      <section className="panel hospital-account-panel">
        <div className="panel-heading">
          <div>
            <h2>Provision a hospital account</h2>
            <p>Only administrators can create hospital-linked accounts.</p>
          </div>
        </div>
        <div className="notice-banner">
          <span className="notice-icon" aria-hidden="true">i</span>
          <span>
            The account is linked to exactly one active hospital. Public registration cannot
            create hospital or elevated-role accounts.
          </span>
        </div>
        {activeHospitals.length === 0 && !error ? (
          <p className="inline-status">No active hospitals are available to provision.</p>
        ) : null}
        {activeHospitals.length > 0 ? (
          <form className="hospital-account-form" onSubmit={(event) => void submit(event)}>
            <label>
              Hospital
              <select
                required
                value={hospitalId}
                onChange={(event) => setHospitalId(event.target.value)}
              >
                {activeHospitals.map((hospital) => (
                  <option key={hospital.id} value={hospital.id}>
                    {hospital.name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Account holder name
              <input
                required
                minLength={2}
                maxLength={150}
                value={fullName}
                onChange={(event) => setFullName(event.target.value)}
              />
            </label>
            <label>
              Email
              <input
                type="email"
                required
                value={email}
                onChange={(event) => setEmail(event.target.value)}
              />
            </label>
            <label>
              Initial password
              <input
                type="password"
                required
                minLength={12}
                maxLength={72}
                value={password}
                onChange={(event) => setPassword(event.target.value)}
              />
            </label>
            <p className="inline-status">
              Use a strong initial password with upper/lowercase letters, a number, and a
              symbol. Passwords are never returned by the API.
            </p>
            <button className="primary-button" type="submit" disabled={busy || !hospitalId}>
              {busy ? "Creating account…" : "Create hospital account"}
            </button>
          </form>
        ) : null}
      </section>

      <section className="panel hospital-account-panel">
        <div className="panel-heading">
          <div>
            <h2>Hospital matching verification</h2>
            <p>
              Only verified, active hospitals with fresh readiness data can receive automatic
              requests.
            </p>
          </div>
        </div>
        <div className="notice-banner">
          <span className="notice-icon" aria-hidden="true">i</span>
          <span>
            Verify an organization only after independent review. This setting does not validate
            live capacity, staffing, bed availability, or ambulance availability.
          </span>
        </div>
        {activeHospitals.map((hospital) => (
          <article className="hospital-request-card" key={hospital.id}>
            <div className="hospital-request-heading">
              <div>
                <p className="eyebrow">HOSPITAL #{hospital.id}</p>
                <h3>{hospital.name}</h3>
              </div>
              <span
                className={`request-status request-status--${hospital.is_verified ? "accepted" : "pending"}`}
              >
                {hospital.is_verified ? "Verified" : "Not verified"}
              </span>
            </div>
            <button
              className={hospital.is_verified ? "danger-button" : "primary-button"}
              type="button"
              disabled={busy}
              onClick={() => void toggleHospitalVerification(hospital)}
            >
              {hospital.is_verified
                ? "Remove from automatic matching"
                : "Verify for automatic matching"}
            </button>
          </article>
        ))}
      </section>
    </div>
  );
}
