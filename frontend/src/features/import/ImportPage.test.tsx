import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it } from "vitest";

import { SessionProvider } from "../../session/SessionContext";
import {
  ANALYST_SESSION,
  authenticated,
  jobFixture,
  jsonResponse,
  mockFetch,
  requestsTo,
} from "../../test/helpers";
import type { FetchHandler } from "../../test/helpers";
import { ImportPage } from "./ImportPage";

const LIMITS = { maxUploadBytes: 10 * 1024 * 1024, maxDataRows: 100_000 };

/** Le serveur publie ses limites au chargement de la page : le faux serveur y répond. */
function mockApi(handler: FetchHandler) {
  return mockFetch((url, init) => (url.endsWith("/limits") ? jsonResponse(LIMITS) : handler(url, init)));
}

function renderImport(session = authenticated()) {
  return render(
    <MemoryRouter initialEntries={["/import"]}>
      <SessionProvider initialState={session}>
        <Routes>
          <Route path="/import" element={<ImportPage />} />
          <Route path="/jobs/:jobId/configurer" element={<p>Configuration du fichier</p>} />
        </Routes>
      </SessionProvider>
    </MemoryRouter>,
  );
}

function csvFile(name = "clients.csv", content = "nom;ville\nAlice;Paris\n") {
  return new File([content], name, { type: "text/csv" });
}

describe("ImportPage", () => {
  it("refuse un fichier qui n'est pas un CSV, sans envoyer d'import", async () => {
    const fetchMock = mockApi(() => jsonResponse({}, 500));
    renderImport();

    // fireEvent contourne le filtre `accept` du navigateur pour tester notre propre contrôle.
    fireEvent.change(screen.getByLabelText(/Glissez votre fichier/i), {
      target: { files: [new File(["x"], "notes.txt", { type: "text/plain" })] },
    });

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Seuls les fichiers .csv sont acceptés.",
    );
    expect(screen.getByRole("button", { name: "Importer le fichier" })).toBeDisabled();
    expect(requestsTo(fetchMock, "POST", "/api/v1/csv/jobs")).toHaveLength(0);
  });

  it("envoie le fichier avec le jeton CSRF puis ouvre la configuration du job", async () => {
    const fetchMock = mockApi(() => jsonResponse(jobFixture({ id: "job-42" }), 201));
    const user = userEvent.setup();
    renderImport();

    await user.upload(screen.getByLabelText(/Glissez votre fichier/i), csvFile());
    expect(screen.getByText(/Fichier sélectionné/)).toHaveTextContent("clients.csv");
    await user.click(screen.getByRole("button", { name: "Importer le fichier" }));

    expect(await screen.findByText("Configuration du fichier")).toBeInTheDocument();
    const [upload] = requestsTo(fetchMock, "POST", "/api/v1/csv/jobs");
    expect(new Headers(upload?.headers).get("X-CSRF-Token")).toBe(ANALYST_SESSION.csrfToken);
    expect(upload?.body).toBeInstanceOf(FormData);
  });

  it("explique qu'aucun espace n'est attribué, sans formulaire", async () => {
    mockApi(() => jsonResponse({}, 500));
    renderImport(authenticated({ ...ANALYST_SESSION, workspace: null, role: null }));

    expect(await screen.findByText("Aucun espace de travail")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Importer le fichier" })).not.toBeInTheDocument();
  });

  it("n'envoie qu'une seule fois lors d'un double clic", async () => {
    let resolveUpload: (response: Response) => void = () => undefined;
    const fetchMock = mockApi(
      () =>
        new Promise<Response>((resolve) => {
          resolveUpload = resolve;
        }),
    );
    const user = userEvent.setup();
    renderImport();
    await user.upload(screen.getByLabelText(/Glissez votre fichier/i), csvFile());

    await user.dblClick(screen.getByRole("button", { name: "Importer le fichier" }));
    await waitFor(() => expect(requestsTo(fetchMock, "POST", "/api/v1/csv/jobs")).toHaveLength(1));
    resolveUpload(jsonResponse(jobFixture({ id: "job-7" }), 201));

    expect(await screen.findByText("Configuration du fichier")).toBeInTheDocument();
    expect(requestsTo(fetchMock, "POST", "/api/v1/csv/jobs")).toHaveLength(1);
  });
});
