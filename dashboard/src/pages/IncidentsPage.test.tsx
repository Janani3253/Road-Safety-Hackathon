import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { AuthProvider } from "../auth/AuthContext";
import { IncidentsPage } from "./IncidentsPage";

describe("IncidentsPage", () => {
  it("renders incident queue and detail workspace cleanly", () => {
    const store = new Map<string, string>();
    Object.defineProperty(globalThis, "localStorage", {
      value: {
        getItem: (key: string) => store.get(key) ?? null,
        setItem: (key: string, value: string) => store.set(key, value),
        removeItem: (key: string) => store.delete(key),
      },
      configurable: true,
    });

    const markup = renderToStaticMarkup(
      <AuthProvider>
        <IncidentsPage />
      </AuthProvider>,
    );

    expect(markup).toContain("Incident queue");
    expect(markup).toContain("Select an incident");
  });
});
