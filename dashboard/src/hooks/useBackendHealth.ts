import { useEffect, useState } from "react";
import { fetchHealth } from "../services/api";

export type BackendHealth = "checking" | "online" | "offline";

export function useBackendHealth(): BackendHealth {
  const [health, setHealth] = useState<BackendHealth>("checking");

  useEffect(() => {
    let active = true;
    const check = async () => {
      try {
        const response = await fetchHealth();
        if (active) setHealth(response.status === "ok" ? "online" : "offline");
      } catch {
        if (active) setHealth("offline");
      }
    };

    void check();
    const intervalId = window.setInterval(() => void check(), 30_000);
    return () => {
      active = false;
      window.clearInterval(intervalId);
    };
  }, []);

  return health;
}

