import { afterEach, describe, expect, it, vi } from "vitest";
import {
  ApiError,
  fetchCurrentUser,
  fetchIncidents,
  mockHospitalCall,
  createHospitalRequest,
  acknowledgeHospitalRequest,
  respondToHospitalRequest,
  createHospitalAccount,
} from "./api";

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("Phase 5 dashboard API service", () => {
  it("fetches the live incident list", async () => {
    vi.stubGlobal("fetch", vi.fn(async () =>
      new Response(
        JSON.stringify({ items: [], total: 0, limit: 100, offset: 0 }),
        { status: 200, headers: { "content-type": "application/json" } },
      ),
    ));

    const response = await fetchIncidents();

    expect(response.total).toBe(0);
    expect(response.items).toEqual([]);
  });

  it("posts a mock hospital call attempt", async () => {
    const fetchMock = vi.fn(async (
      _input: string | URL | Request,
      _init?: RequestInit,
    ) =>
      new Response(
        JSON.stringify({ id: 12, status: "initiated" }),
        { status: 201, headers: { "content-type": "application/json" } },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    await mockHospitalCall(45, {
      hospital_id: 7,
      approved_by_user_id: 3,
      notes: "Mock test",
    });

    expect(fetchMock).toHaveBeenCalledOnce();
    expect(fetchMock.mock.calls[0][0]).toContain("/hospital-calls");
    expect(fetchMock.mock.calls[0][1]?.method).toBe("POST");
    expect(fetchMock.mock.calls[0][1]?.body).toContain("Mock test");
  });

  it("validates the current dashboard user with the bearer token", async () => {
    const fetchMock = vi.fn(async (
      _input: string | URL | Request,
      _init?: RequestInit,
    ) =>
      new Response(
        JSON.stringify({
          id: 8,
          full_name: "Test Dispatcher",
          email: "dispatcher@example.test",
          role: "dispatcher",
          is_active: true,
        }),
        { status: 200, headers: { "content-type": "application/json" } },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    const user = await fetchCurrentUser("test-token");

    expect(user.role).toBe("dispatcher");
    expect(fetchMock.mock.calls[0][0]).toContain("/api/v1/auth/me");
    expect(fetchMock.mock.calls[0][1]?.headers).toEqual({
      authorization: "Bearer test-token",
    });
  });

  it("exposes the backend status for a rejected session response", async () => {
    vi.stubGlobal("fetch", vi.fn(async () =>
      new Response('{"detail":"Invalid or expired access token"}', {
        status: 401,
      }),
    ));

    await expect(fetchCurrentUser("expired-token")).rejects.toMatchObject({
      status: 401,
    } satisfies Partial<ApiError>);
  });

  it("creates a dispatcher-approved hospital request with the authenticated token", async () => {
    vi.stubGlobal("localStorage", {
      getItem: () => "dispatcher-token",
    });
    const fetchMock = vi.fn(async (
      _input: string | URL | Request,
      _init?: RequestInit,
    ) =>
      new Response(
        JSON.stringify({ id: 19, incident_id: 45, hospital_id: 7, status: "pending" }),
        { status: 201, headers: { "content-type": "application/json" } },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    await createHospitalRequest(45, {
      hospital_id: 7,
      request_notes: "Please review this incident.",
    });

    expect(fetchMock.mock.calls[0][0]).toContain(
      "/api/v1/incidents/45/hospital-requests",
    );
    expect(fetchMock.mock.calls[0][1]?.headers).toMatchObject({
      authorization: "Bearer dispatcher-token",
      "content-type": "application/json",
    });
    expect(JSON.parse(String(fetchMock.mock.calls[0][1]?.body))).toEqual({
      hospital_id: 7,
      request_notes: "Please review this incident.",
    });
  });

  it("acknowledges and records a hospital response using separate API actions", async () => {
    const paths: string[] = [];
    const fetchMock = vi.fn(async (
      input: string | URL | Request,
      init?: RequestInit,
    ) => {
      paths.push(`${init?.method} ${String(input)}`);
      return new Response(
        JSON.stringify({ id: 19, status: "information_requested" }),
        { status: 200, headers: { "content-type": "application/json" } },
      );
    });
    vi.stubGlobal("fetch", fetchMock);

    await acknowledgeHospitalRequest(19);
    await respondToHospitalRequest(19, {
      decision: "information_requested",
      information_request: "Please clarify the reported victim count.",
    });

    expect(paths[0]).toContain("POST http://127.0.0.1:8000/api/v1/hospitals/me/requests/19/acknowledge");
    expect(paths[1]).toContain("POST http://127.0.0.1:8000/api/v1/hospitals/me/requests/19/response");
    expect(JSON.parse(String(fetchMock.mock.calls[1][1]?.body))).toEqual({
      decision: "information_requested",
      information_request: "Please clarify the reported victim count.",
    });
  });

  it("provisions hospital accounts through the hospital-scoped admin route", async () => {
    const fetchMock = vi.fn(async (
      _input: string | URL | Request,
      _init?: RequestInit,
    ) =>
      new Response(
        JSON.stringify({
          id: 11,
          role: "hospital",
          hospital_id: 7,
          is_active: true,
        }),
        { status: 201, headers: { "content-type": "application/json" } },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    const account = await createHospitalAccount(7, {
      full_name: "Hospital Coordinator",
      email: "coordinator@example.com",
      password: "StrongPass1!",
    });

    expect(account.role).toBe("hospital");
    expect(account.hospital_id).toBe(7);
    expect(fetchMock.mock.calls[0][0]).toContain("/api/v1/hospitals/7/users");
  });
});
