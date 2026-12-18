import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { createHospitalAccount, fetchHospitals } from "../services/api";
import type { Hospital } from "../types/api";

export function HospitalAccountsPage() {
  const [hospitals, setHospitals] = useState<Hospital[]>([]);
  const [hospitalId, setHospitalId] = useState("");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const activeHospitals = hospitals.filter((hospital) => hospital.status === "active");

  useEffect(() => {
    void fetchHospitals()
      .then((items) => {
        setHospitals(items);
        const firstActiveHospital = items.find(
          (hospital) => hospital.status === "active",
        );
        setHospitalId(firstActiveHospital ? String(firstActiveHospital.id) : "");
      })
      .catch((caught: unknown) => {
        setError(caught instanceof Error ? caught.message : "Could not load hospitals.");
      });
  }, []);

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

  return (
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
  );
}
