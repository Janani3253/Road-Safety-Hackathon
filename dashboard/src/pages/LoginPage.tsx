import { useState } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import markUrl from "../assets/rescuepulse-mark.svg";

export function LoginPage() {
  const auth = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  if (auth.token && auth.user?.role === "hospital") {
    return <Navigate to="/hospital" replace />;
  }
  if (auth.token && auth.user) return <Navigate to="/" replace />;

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setLoading(true);
    setError("");
    try {
      await auth.login(email, password);
      const next = (location.state as { from?: string } | null)?.from ?? "/";
      navigate(next, { replace: true });
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Login failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="login-shell">
      <form className="login-card" onSubmit={submit}>
        <div className="login-brand">
          <img className="brand-symbol" src={markUrl} alt="" />
          <span>
            <strong>RescuePulse AI</strong>
            <small>EMERGENCY RESPONSE</small>
          </span>
        </div>
        <p className="eyebrow">RESCUEPULSE AI</p>
        <h1>Authorized access</h1>
        <p className="page-subtitle">Sign in with your active dispatcher, administrator, or hospital account.</p>
        {error ? <div className="api-error" role="alert">{error}</div> : null}
        <label>Email<input type="email" required value={email} onChange={(event) => setEmail(event.target.value)} /></label>
        <label>Password<input type="password" required value={password} onChange={(event) => setPassword(event.target.value)} /></label>
        <button type="submit" disabled={loading}>{loading ? "Signing in…" : "Sign in"}</button>
      </form>
    </main>
  );
}
