import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { AuthProvider } from "../auth/AuthContext";
import { HospitalOperationsPage } from "./HospitalOperationsPage";

describe("HospitalOperationsPage", () => {
  it("renders loading workspace cleanly", () => {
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
        <HospitalOperationsPage />
      </AuthProvider>,
    );

    expect(markup).toContain("Loading hospital operations");
  });
});
