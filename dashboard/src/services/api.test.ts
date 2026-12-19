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
  fetchHospitalApplications,
  approveHospitalApplication,
  rejectHospitalApplication,
  assignHospitalAmbulance,
  advanceDemoTracking,
  createDemoAmbulance,
  setHospitalVerification,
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

  it("creates labelled DEMO ambulances through the hospital endpoint", async () => {
    const fetchMock = vi.fn(async (
      _input: string | URL | Request,
      _init?: RequestInit,
    ) =>
      new Response(
        JSON.stringify({
          id: 21,
          vehicle_number: "DEMO-AMB-01",
          status: "available",
          latitude: 12.98,
          longitude: 77.59,
          demo_tracking: true,
        }),
        { status: 201, headers: { "content-type": "application/json" } },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    await createDemoAmbulance({
      vehicle_number: "DEMO-AMB-01",
      latitude: 12.98,
      longitude: 77.59,
    });

    expect(fetchMock.mock.calls[0][0]).toContain(
      "/api/v1/hospitals/me/demo-ambulances",
    );
    expect(fetchMock.mock.calls[0][1]?.method).toBe("POST");
    expect(fetchMock.mock.calls[0][1]?.body).toContain(
      '"vehicle_number":"DEMO-AMB-01"',
    );
  });

  it("advances only the hospital-scoped DEMO tracking endpoint", async () => {
    const fetchMock = vi.fn(async (
      _input: string | URL | Request,
      _init?: RequestInit,
    ) =>
      new Response(
        JSON.stringify({
          id: 31,
          incident_id: 44,
          hospital_id: 8,
          hospital_name: "DEMO ONLY - Test Hospital",
          status: "accepted",
          demo_tracking: true,
          assignment_status: "en_route",
          assigned_ambulance: "DEMO-AMB-01",
          assigned_ambulance_latitude: 12.98,
          assigned_ambulance_longitude: 77.59,
          distance_to_incident_km: 1.24,
        }),
        { status: 200, headers: { "content-type": "application/json" } },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    await advanceDemoTracking(31);

    expect(fetchMock.mock.calls[0][0]).toContain(
      "/api/v1/hospitals/me/requests/31/demo-tracking/step",
    );
    expect(fetchMock.mock.calls[0][1]?.method).toBe("POST");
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

  it("loads and reviews hospital applications through admin endpoints", async () => {
    vi.stubGlobal("localStorage", {
      getItem: () => "admin-token",
    });
    const fetchMock = vi.fn(async (
      input: string | URL | Request,
      _init?: RequestInit,
    ) => new Response(
      JSON.stringify(
        String(input).endsWith("/applications")
          ? [{
              id: 1,
              hospital_name: "Northside Hospital",
              registration_license_id: "LIC-2026-001",
              address: "10 Main Road",
              city: "Bengaluru",
              state: "Karnataka",
              postal_code: "560001",
              phone: "+14155552670",
              emergency_department_phone: "+14155552671",
              administrator_name: "Hospital Administrator",
              email: "hospital-application@example.com",
              latitude: 12.9716,
              longitude: 77.5946,
              facilities: ["Emergency department", "Imaging"],
              reported_ambulance_count: 2,
              emergency_department_status: "ready",
              status: "pending_verification",
              reviewed_by_user_id: null,
              reviewed_at: null,
              review_note: null,
              created_at: "2026-12-19T10:00:00Z",
            }]
          : { id: 9, role: "hospital", hospital_id: 7, is_active: true },
      ),
      { status: String(input).endsWith("/approve") ? 201 : 200 },
    ));
    vi.stubGlobal("fetch", fetchMock);

    const applications = await fetchHospitalApplications();
    const account = await approveHospitalApplication(1);

    expect(applications[0].status).toBe("pending_verification");
    expect(applications[0].hospital_name).toBe("Northside Hospital");
    expect(applications[0].administrator_name).toBe("Hospital Administrator");
    expect(applications[0].emergency_department_phone).toBe("+14155552671");
    expect(applications[0].facilities).toEqual([
      "Emergency department",
      "Imaging",
    ]);
    expect(account.role).toBe("hospital");
    expect(fetchMock.mock.calls[0][0]).toContain("/api/v1/hospitals/applications");
    expect(fetchMock.mock.calls[0][1]?.headers).toMatchObject({
      authorization: "Bearer admin-token",
    });
    expect(fetchMock.mock.calls[1][0]).toContain(
      "/api/v1/hospitals/applications/1/approve",
    );
    expect(fetchMock.mock.calls[1][1]?.headers).toMatchObject({
      authorization: "Bearer admin-token",
    });

    await rejectHospitalApplication(4, "License could not be verified.");
    expect(fetchMock.mock.calls[2][1]?.method).toBe("POST");
    expect(JSON.parse(String(fetchMock.mock.calls[2][1]?.body))).toEqual({
      review_note: "License could not be verified.",
    });
  });

  it("uses the admin verification endpoint for automatic hospital matching", async () => {
    const fetchMock = vi.fn(async (
      _input: string | URL | Request,
      _init?: RequestInit,
    ) => new Response(
        JSON.stringify({ id: 8, name: "Verified Hospital", is_verified: true }),
        { status: 200, headers: { "content-type": "application/json" } },
      ));
    vi.stubGlobal("fetch", fetchMock);

    const hospital = await setHospitalVerification(8, true);

    expect(hospital.is_verified).toBe(true);
    expect(fetchMock.mock.calls[0][0]).toContain(
      "/api/v1/hospitals/8/verification",
    );
    expect(JSON.parse(String(fetchMock.mock.calls[0][1]?.body))).toEqual({
      is_verified: true,
    });
  });

  it("assigns an ambulance through the hospital-scoped request route", async () => {
    const fetchMock = vi.fn(async (
      _input: string | URL | Request,
      _init?: RequestInit,
    ) => new Response(
        JSON.stringify({
          id: 19,
          status: "accepted",
          assigned_ambulance: "RP-AMB-01",
          assignment_status: "assigned",
        }),
        { status: 200, headers: { "content-type": "application/json" } },
      ));
    vi.stubGlobal("fetch", fetchMock);

    const request = await assignHospitalAmbulance(19, 42);

    expect(request.assigned_ambulance).toBe("RP-AMB-01");
    expect(fetchMock.mock.calls[0][0]).toContain(
      "/api/v1/hospitals/me/requests/19/ambulance",
    );
    expect(JSON.parse(String(fetchMock.mock.calls[0][1]?.body))).toEqual({
      ambulance_id: 42,
    });
  });
});
