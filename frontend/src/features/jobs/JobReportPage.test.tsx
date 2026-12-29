import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it } from "vitest";

import { SessionProvider } from "../../session/SessionContext";
import { authenticated, jobFixture, jsonResponse, mockFetch } from "../../test/helpers";
import { JobHistoryPage } from "./JobHistoryPage";
import { JobReportPage } from "./JobReportPage";

function renderReport() {
  return render(
    <MemoryRouter initialEntries={["/jobs/job-1"]}>
      <SessionProvider initialState={authenticated()}>
        <Routes>
          <Route path="/jobs/:jobId" element={<JobReportPage />} />
          <Route path="/jobs" element={<JobHistoryPage />} />
        </Routes>
      </SessionProvider>
    </MemoryRouter>,
  );
}

const COMPLETED = jobFixture({
  status: "COMPLETED",
  downloadable: true,
  options: { trimValues: true, normalizeEmptyValues: true, removeExactDuplicates: true, hasHeader: null },
  report: {
    rowsIn: 4,
    rowsOut: 3,
    duplicatesRemoved: 1,
    cellsModified: 4,
    formulaEscapedCells: 0,
    errorCount: 0,
  },
});

describe("JobReportPage", () => {
  it("présente les compteurs avant/après et le lien de téléchargement d'un job terminé", async () => {
    mockFetch(() => jsonResponse(COMPLETED));
    renderReport();

    const report = await screen.findByRole("region", { name: "Rapport de nettoyage" });
    expect(report).toBeInTheDocument();
    expect(screen.getByText("Doublons supprimés").nextElementSibling).toHaveTextContent("1");
    expect(screen.getByText("Lignes entrantes").nextElementSibling).toHaveTextContent("4");
    expect(screen.getByRole("link", { name: "Télécharger le fichier nettoyé" })).toHaveAttribute(
      "href",
      "/api/v1/csv/jobs/job-1/download",
    );
  });

  it("affiche la raison d'un échec de traitement, lisible", async () => {
    mockFetch(() =>
      jsonResponse(
        jobFixture({
          status: "FAILED",
          failure: { code: "MALFORMED_CSV", message: "Ligne 3 : 2 champs trouvés, 3 attendus." },
        }),
      ),
    );
    renderReport();

    expect(await screen.findByText("Le traitement a échoué.")).toBeInTheDocument();
    expect(screen.getByText("Ligne 3 : 2 champs trouvés, 3 attendus.")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Télécharger le fichier nettoyé" })).toBeNull();
  });

  it("supprime le fichier après confirmation explicite, puis revient à l'historique", async () => {
    const fetchMock = mockFetch((url, init) => {
      if (init.method === "DELETE") {
        return new Response(null, { status: 204 });
      }
      if (url.includes("/csv/jobs?page=")) {
        // Historique vide après suppression.
        return jsonResponse({ items: [], page: 1, pageSize: 20, total: 0 });
      }
      return jsonResponse(COMPLETED);
    });
    const user = userEvent.setup();
    renderReport();

    await user.click(await screen.findByRole("button", { name: "Supprimer le fichier" }));
    expect(screen.getByRole("dialog", { name: "Supprimer ce fichier ?" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Supprimer définitivement" }));

    expect(await screen.findByText("Le fichier et son rapport ont été supprimés.")).toBeInTheDocument();
    const deletion = fetchMock.mock.calls.find(([, init]) => init?.method === "DELETE");
    expect(deletion?.[0]).toBe("/api/v1/csv/jobs/job-1");
  });

  it("décrit les règles appliquées et le profil utilisé, avec un lien vers son historique", async () => {
    mockFetch(() =>
      jsonResponse({
        ...COMPLETED,
        rulesSource: { profileId: "profile-1", profileName: "Clients standard", profileVersion: 2 },
      }),
    );
    renderReport();

    expect(
      await screen.findByText(
        "espaces supprimés · valeurs vides harmonisées · doublons supprimés · en-tête détecté automatiquement",
      ),
    ).toBeInTheDocument();
    expect(screen.getByText(/Profil : Clients standard \(version 2\)/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Historique des règles" })).toHaveAttribute(
      "href",
      "/profils/profile-1",
    );
  });

  it("garde le nom et la version d'un profil supprimé, sans lien vers son historique", async () => {
    mockFetch(() =>
      jsonResponse({
        ...COMPLETED,
        rulesSource: { profileId: null, profileName: "Ancien profil", profileVersion: 1 },
      }),
    );
    renderReport();

    expect(await screen.findByText(/Profil : Ancien profil \(version 1\)/)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Historique des règles" })).toBeNull();
  });

  it("affiche l'avancement des lignes pendant le traitement", async () => {
    mockFetch(() =>
      jsonResponse(
        jobFixture({
          status: "PROCESSING",
          processedRows: 400,
          profile: { delimiter: ",", hasHeader: true, columnCount: 3, rowCount: 900 },
        }),
      ),
    );
    renderReport();

    expect(await screen.findByText("Lignes traitées : 400 sur 900")).toBeInTheDocument();
    expect(screen.getByRole("progressbar", { name: "Avancement du traitement" })).toHaveAttribute(
      "value",
      "400",
    );
  });
});
