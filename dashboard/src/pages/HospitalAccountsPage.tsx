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

export function HospitalAccountsPage() {
  const [hospitals, setHospitals] = useState<Hospital[]>([]);
  const [applications, setApplications] = useState<HospitalApplication[]>([]);
  const [hospitalId, setHospitalId] = useState("");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [reviewNote, setReviewNote] = useState("");
  const [reviewingId, setReviewingId] = useState<number | null>(null);
  const activeHospitals = hospitals.filter((hospital) => hospital.status === "active");
  const pendingApplications = applications.filter(
    (application) => application.status === "pending_verification",
  );

  useEffect(() => {
    void Promise.all([fetchHospitals(), fetchHospitalApplications()])
      .then(([items, pendingApplications]) => {
        setHospitals(items);
        setApplications(pendingApplications);
        const firstActiveHospital = items.find((hospital) => hospital.status === "active");
        setHospitalId(firstActiveHospital ? String(firstActiveHospital.id) : "");
      })
      .catch((caught: unknown) => {
        setError(caught instanceof Error ? caught.message : "Could not load hospital data.");
      });
  }, []);

  async function reviewApplication(application: HospitalApplication, approve: boolean) {
    setBusy(true);
    setError("");
    setSuccess("");
    try {
      if (approve) {
        const account = await approveHospitalApplication(application.id);
        setSuccess(`Application approved. Hospital account ${account.email} is active.`);
      } else {
        if (reviewNote.trim().length < 3) {
          setError("Enter a review reason before rejecting an application.");
          return;
        }
        await rejectHospitalApplication(application.id, reviewNote.trim());
        setSuccess(`Application for ${application.hospital_name} was rejected.`);
        setReviewNote("");
      }
      setApplications((current) => current.filter((item) => item.id !== application.id));
      const updatedHospitals = await fetchHospitals();
      setHospitals(updatedHospitals);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not review the application.");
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
      setSuccess(`Hospital account created for ${account.email}${hospital ? ` at ${hospital.name}` : ""}.`);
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
      setHospitals((items) => items.map((item) => item.id === updated.id ? updated : item));
      setSuccess(
        updated.is_verified
          ? `${updated.name} is enabled for verified-hospital matching.`
          : `${updated.name} is excluded from automatic matching.`,
      );
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not update hospital verification.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="hospital-account-workspace">
    <section className="panel hospital-account-panel">
      <div className="panel-heading">
        <div><h2>Hospital applications</h2><p>Verify the organization and authorized administrator before approval.</p></div>
        <button className="secondary-button" type="button" disabled={busy} onClick={() => {
          setBusy(true);
          void Promise.all([fetchHospitals(), fetchHospitalApplications()])
            .then(([items, pending]) => {
              setHospitals(items);
              setApplications(pending);
              setError("");
            })
            .catch((caught: unknown) => setError(caught instanceof Error ? caught.message : "Could not refresh applications."))
            .finally(() => setBusy(false));
        }}>Refresh</button>
      </div>
      <div className="notice-banner">
        <span className="notice-icon" aria-hidden="true">i</span>
        <span>Submitted license, readiness, facilities, location, and ambulance counts are applicant-provided. Verify the organization before approval; approval creates an account but does not enable automatic matching. Matching eligibility must be enabled separately after independent review. No ambulance is created or dispatched by approving.</span>
      </div>
      {pendingApplications.length === 0 ? <p className="inline-status">No pending hospital applications.</p> : (
        <div className="hospital-request-list">
          {pendingApplications.map((application) => (
            <article className="hospital-request-card" key={application.id}>
              <div className="hospital-request-heading">
                <div><p className="eyebrow">APPLICATION #{application.id}</p><h3>{application.hospital_name}</h3></div>
                <span className="request-status request-status--pending">Pending verification</span>
              </div>
              <dl className="detail-list">
                <div><dt>License / registration</dt><dd>{application.registration_license_id ?? "Not provided"}</dd></div>
                <div><dt>Address</dt><dd>{application.address}, {application.city}, {application.state} {application.postal_code}</dd></div>
                <div><dt>Contact</dt><dd>{application.phone} · Emergency: {application.emergency_department_phone}</dd></div>
                <div><dt>Administrator</dt><dd>{application.administrator_name} · {application.email}</dd></div>
                <div><dt>Applicant-reported ambulances</dt><dd>{application.reported_ambulance_count}</dd></div>
                <div><dt>Applicant-reported readiness</dt><dd>{application.emergency_department_status ?? "Not reported"}</dd></div>
                <div><dt>Facilities</dt><dd>{application.facilities?.join(", ") || "Not reported"}</dd></div>
                <div><dt>Coordinates</dt><dd>{application.latitude == null || application.longitude == null ? "Not provided" : `${application.latitude}, ${application.longitude}`}</dd></div>
              </dl>
              <label className="application-review-note">
                Rejection reason (required only when rejecting)
                <textarea value={reviewingId === application.id ? reviewNote : ""} onFocus={() => setReviewingId(application.id)} onChange={(event) => {
                  setReviewingId(application.id);
                  setReviewNote(event.target.value);
                }} maxLength={2000} />
              </label>
              <div className="hospital-response-actions">
                <button className="primary-button" type="button" disabled={busy} onClick={() => void reviewApplication(application, true)}>Approve and create hospital account</button>
                <button className="danger-button" type="button" disabled={busy || reviewNote.trim().length < 3} onClick={() => void reviewApplication(application, false)}>Reject application</button>
              </div>
            </article>
          ))}
        </div>
      )}
    </section>
    <section className="panel hospital-account-panel">
      <div className="panel-heading">
        <div><h2>Provision a hospital account</h2><p>Only administrators can create hospital-linked accounts.</p></div>
      </div>
      <div className="notice-banner">
        <span className="notice-icon" aria-hidden="true">i</span>
        <span>The account is linked to exactly one active hospital. Public registration cannot create hospital or elevated-role accounts.</span>
      </div>
      {error ? <div className="api-error" role="alert">{error}</div> : null}
      {success ? <div className="hospital-success" role="status">{success}</div> : null}
      {activeHospitals.length === 0 && !error ? <p className="inline-status">No active hospitals are available to provision.</p> : null}
      {activeHospitals.length > 0 ? (
        <form className="hospital-account-form" onSubmit={(event) => void submit(event)}>
          <label>
            Hospital
            <select required value={hospitalId} onChange={(event) => setHospitalId(event.target.value)}>
              {activeHospitals.map((hospital) => (
                <option key={hospital.id} value={hospital.id}>
                  {hospital.name}
                </option>
              ))}
            </select>
          </label>
          <label>Account holder name<input required minLength={2} maxLength={150} value={fullName} onChange={(event) => setFullName(event.target.value)} /></label>
          <label>Email<input type="email" required value={email} onChange={(event) => setEmail(event.target.value)} /></label>
          <label>Initial password<input type="password" required minLength={12} maxLength={72} value={password} onChange={(event) => setPassword(event.target.value)} /></label>
          <p className="inline-status">Use a strong initial password with upper/lowercase letters, a number, and a symbol. Passwords are never returned by the API.</p>
          <button className="primary-button" type="submit" disabled={busy || !hospitalId}>
            {busy ? "Creating account…" : "Create hospital account"}
          </button>
        </form>
      ) : null}
    </section>
    <section className="panel hospital-account-panel">
      <div className="panel-heading">
        <div><h2>Hospital matching verification</h2><p>Only verified, active hospitals with fresh readiness data can receive automatic requests.</p></div>
      </div>
      <div className="notice-banner">
        <span className="notice-icon" aria-hidden="true">i</span>
        <span>Verify an organization only after independent review. This setting does not validate live capacity, staffing, bed availability, or ambulance availability.</span>
      </div>
      {activeHospitals.map((hospital) => (
        <article className="hospital-request-card" key={hospital.id}>
          <div className="hospital-request-heading">
            <div><p className="eyebrow">HOSPITAL #{hospital.id}</p><h3>{hospital.name}</h3></div>
            <span className={`request-status request-status--${hospital.is_verified ? "accepted" : "pending"}`}>
              {hospital.is_verified ? "Verified" : "Not verified"}
            </span>
          </div>
          <button
            className={hospital.is_verified ? "danger-button" : "primary-button"}
            type="button"
            disabled={busy}
            onClick={() => void toggleHospitalVerification(hospital)}
          >
            {hospital.is_verified ? "Remove from automatic matching" : "Verify for automatic matching"}
          </button>
        </article>
      ))}
    </section>
    </div>
  );
}
