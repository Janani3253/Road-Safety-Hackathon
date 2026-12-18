import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { DashboardPage } from "./DashboardPage";

describe("DashboardPage system status", () => {
  it("does not present unchecked dependencies as live health checks", () => {
    const markup = renderToStaticMarkup(<DashboardPage />);

    expect(markup).toContain("Liveness check shown in the top bar");
    expect(markup).toContain("Connection state is not checked on this page");
    expect(markup).toContain("5-second polling; coordination events use WebSocket");
    expect(markup).not.toContain(">HEALTH</span>");
    expect(markup).not.toContain(">READINESS</span>");
    expect(markup).not.toContain(">ENABLED</span>");
  });
});
