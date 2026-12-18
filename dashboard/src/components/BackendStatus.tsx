import type { BackendHealth } from "../hooks/useBackendHealth";

const labels: Record<BackendHealth, string> = {
  checking: "Checking API",
  online: "API connected",
  offline: "API unavailable",
};

export function BackendStatus({ health }: { health: BackendHealth }) {
  return (
    <div className={`backend-status backend-status--${health}`} role="status">
      <span className="status-dot" />
      <span>{labels[health]}</span>
    </div>
  );
}

