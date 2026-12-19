import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { HospitalAccountsPage } from "./HospitalAccountsPage";

describe("HospitalAccountsPage", () => {
  it("renders status filter tabs for pending, approved, and rejected applications", () => {
    const markup = renderToStaticMarkup(<HospitalAccountsPage />);

    expect(markup).toContain("Hospital applications");
    expect(markup).toContain("All (0)");
    expect(markup).toContain("Pending Verification (0)");
    expect(markup).toContain("Approved (0)");
    expect(markup).toContain("Rejected (0)");
    expect(markup).toContain("Hospital matching verification");
  });
});
