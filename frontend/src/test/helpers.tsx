import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { vi } from "vitest";

import type { CleaningProfile, CsvJob, Preview, Session } from "../api/types";
import { SessionProvider } from "../session/SessionContext";
import type { SessionState } from "../session/SessionContext";

export const ANALYST_SESSION: Session = {
  user: { id: "user-1", email: "analyste@example.com" },
  workspace: { id: "ws-1", name: "Espace de analyste", retentionHours: 24 },
  role: "ANALYST",
  csrfToken: "csrf-test",
};

export const ADMIN_SESSION: Session = { ...ANALYST_SESSION, role: "ADMIN" };

export function authenticated(session: Session = ANALYST_SESSION): SessionState {
  return { status: "authenticated", session };
}

export function jobFixture(overrides: Partial<CsvJob> = {}): CsvJob {
  return {
    id: "job-1",
    status: "UPLOADED",
    originalFilename: "clients.csv",
    sizeBytes: 2048,
    profile: { delimiter: ",", hasHeader: true, columnCount: 4, rowCount: 4 },
    options: null,
    rulesSource: null,
    report: null,
    failure: null,
    attempts: 0,
    processedRows: 0,
    downloadable: false,
    createdAt: "2026-01-01T12:00:00Z",
    updatedAt: "2026-01-01T12:00:00Z",
    expiresAt: "2026-01-02T12:00:00Z",
    ...overrides,
  };
}

/** Profil « Clients standard », en version 2 : doublons conservés, première ligne = en-tête. */
export function profileFixture(overrides: Partial<CleaningProfile> = {}): CleaningProfile {
  return {
    id: "profile-1",
    name: "Clients standard",
    version: 2,
    options: {
      trimValues: true,
      normalizeEmptyValues: true,
      removeExactDuplicates: false,
      hasHeader: true,
    },
    createdAt: "2026-01-01T12:00:00Z",
    updatedAt: "2026-01-02T12:00:00Z",
    changedAt: "2026-01-02T12:00:00Z",
    ...overrides,
  };
}

export function previewFixture(overrides: Partial<Preview> = {}): Preview {
  return {
    columns: ["nom", "ville"],
    rows: [
      ["Alice", "Paris"],
      ["Bob", ""],
    ],
    delimiter: ",",
    hasHeader: true,
    previewLimit: 20,
    totalRows: 2,
    ...overrides,
  };
}

/** Rend l'application derrière un routeur mémoire, avec un état de session fixé. */
export function renderAt(
  route: string,
  options: { session?: SessionState; routes?: ReactElement } = {},
) {
  return render(
    <MemoryRouter initialEntries={[route]}>
      <SessionProvider initialState={options.session ?? authenticated()}>
        {options.routes ?? <Routes><Route path="*" element={null} /></Routes>}
      </SessionProvider>
    </MemoryRouter>,
  );
}

export function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

export function errorResponse(status: number, code: string, message: string, fields?: unknown[]) {
  return jsonResponse({ error: { code, message, requestId: "req-test-123", fields } }, status);
}

export type FetchHandler = (url: string, init: RequestInit) => Response | Promise<Response>;

/** Remplace fetch par un gestionnaire de test et retourne le mock pour inspecter les appels. */
export function mockFetch(handler: FetchHandler) {
  const mock = vi.fn((input: RequestInfo | URL, init: RequestInit = {}) =>
    Promise.resolve(handler(requestUrl(input), init)),
  );
  vi.stubGlobal("fetch", mock);
  return mock;
}

/** Adresse d'une requête fetch, sous forme de texte. */
export function requestUrl(input: RequestInfo | URL): string {
  if (typeof input === "string") {
    return input;
  }
  return input instanceof URL ? input.href : input.url;
}

/** Requêtes envoyées à une route avec une méthode donnée, dans l'ordre d'envoi. */
export function requestsTo(
  fetchMock: ReturnType<typeof mockFetch>,
  method: string,
  path: string,
): RequestInit[] {
  return fetchMock.mock.calls
    .filter(([input, init]) => requestUrl(input) === path && init?.method === method)
    .map(([, init]) => init ?? {});
}

/** Corps JSON des requêtes envoyées à une route, pour vérifier ce qui part réellement vers l'API. */
export function jsonBodies(
  fetchMock: ReturnType<typeof mockFetch>,
  method: string,
  path: string,
): unknown[] {
  return requestsTo(fetchMock, method, path).map((init) => JSON.parse(init.body as string) as unknown);
}
