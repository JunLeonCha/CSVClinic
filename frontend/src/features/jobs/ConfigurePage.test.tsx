import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it } from "vitest";

import type { CleaningOptions, CsvJob } from "../../api/types";
import { SessionProvider } from "../../session/SessionContext";
import {
  authenticated,
  errorResponse,
  jobFixture,
  jsonBodies,
  jsonResponse,
  mockFetch,
  previewFixture,
  profileFixture,
} from "../../test/helpers";
import { ConfigurePage } from "./ConfigurePage";

const SAVED = profileFixture();
const SAVED_OPTION = "Clients standard (version 2)";
const RUN_PATH = "/api/v1/csv/jobs/job-1/run";
const PROFILES_PATH = "/api/v1/cleaning-profiles";

function renderConfigure() {
  return render(
    <MemoryRouter initialEntries={["/jobs/job-1/configurer"]}>
      <SessionProvider initialState={authenticated()}>
        <Routes>
          <Route path="/jobs/:jobId/configurer" element={<ConfigurePage />} />
          <Route path="/jobs/:jobId" element={<p>Suivi du job</p>} />
        </Routes>
      </SessionProvider>
    </MemoryRouter>,
  );
}

/** Faux serveur de la page : job, aperçu, profils de l'espace, lancement et création de profil. */
function mockConfigure(overrides: { job?: CsvJob; preview?: Response; run?: Response } = {}) {
  return mockFetch((url, init) => {
    if (url === RUN_PATH) {
      return overrides.run ?? jsonResponse(jobFixture({ status: "QUEUED" }));
    }
    if (url === PROFILES_PATH && init.method === "POST") {
      const body = JSON.parse(init.body as string) as { name: string; options: CleaningOptions };
      return jsonResponse(
        profileFixture({ id: "profile-2", name: body.name, version: 1, options: body.options }),
        201,
      );
    }
    if (url === "/api/v1/csv/jobs/job-1/preview") {
      return overrides.preview ?? jsonResponse(previewFixture());
    }
    if (url === "/api/v1/csv/jobs/job-1") {
      return jsonResponse(overrides.job ?? jobFixture());
    }
    if (url.startsWith(`${PROFILES_PATH}?`)) {
      return jsonResponse({ items: [SAVED], page: 1, pageSize: 100, total: 1 });
    }
    return jsonResponse({}, 404);
  });
}

describe("ConfigurePage", () => {
  it("affiche l'aperçu, les profils de l'espace et les règles par défaut", async () => {
    mockConfigure();
    renderConfigure();

    expect(await screen.findByRole("heading", { name: "Configurer le nettoyage" })).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "ville" })).toBeInTheDocument();
    expect(screen.getByText("vide")).toBeInTheDocument();
    expect(await screen.findByRole("option", { name: SAVED_OPTION })).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: "Supprimer les doublons stricts" })).toBeChecked();
  });

  it("applique un profil aux règles, puis rattache le fichier à ce profil au lancement", async () => {
    const fetchMock = mockConfigure();
    const user = userEvent.setup();
    renderConfigure();

    await screen.findByRole("option", { name: SAVED_OPTION });
    await user.selectOptions(screen.getByRole("combobox", { name: "Profil appliqué" }), SAVED.id);
    expect(screen.getByRole("checkbox", { name: "Supprimer les doublons stricts" })).not.toBeChecked();

    await user.click(screen.getByRole("button", { name: "Lancer le nettoyage" }));

    expect(await screen.findByText("Suivi du job")).toBeInTheDocument();
    expect(jsonBodies(fetchMock, "POST", RUN_PATH)).toEqual([
      {
        trimValues: true,
        normalizeEmptyValues: true,
        removeExactDuplicates: false,
        hasHeader: true,
        profileId: "profile-1",
        profileVersion: 2,
      },
    ]);
  });

  it("détache le fichier du profil dès qu'une règle change", async () => {
    const fetchMock = mockConfigure();
    const user = userEvent.setup();
    renderConfigure();

    await screen.findByRole("option", { name: SAVED_OPTION });
    await user.selectOptions(screen.getByRole("combobox", { name: "Profil appliqué" }), SAVED.id);
    await user.click(screen.getByRole("checkbox", { name: "Supprimer les doublons stricts" }));

    expect(screen.getByText(/ne sera pas rattaché au profil « Clients standard »/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Lancer le nettoyage" }));

    expect(await screen.findByText("Suivi du job")).toBeInTheDocument();
    expect(jsonBodies(fetchMock, "POST", RUN_PATH)).toEqual([
      {
        trimValues: true,
        normalizeEmptyValues: true,
        removeExactDuplicates: true,
        hasHeader: true,
        profileId: null,
        profileVersion: null,
      },
    ]);
  });

  it("enregistre les règles courantes comme profil et le sélectionne", async () => {
    const fetchMock = mockConfigure();
    const user = userEvent.setup();
    renderConfigure();

    await user.type(await screen.findByLabelText("Nom du profil"), "  Nouveau profil  ");
    await user.click(screen.getByRole("button", { name: "Enregistrer le profil" }));

    expect(await screen.findByText("Profil « Nouveau profil » enregistré (version 1).")).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Profil appliqué" })).toHaveValue("profile-2");
    expect(screen.queryByText(/ne sera pas rattaché/)).toBeNull();
    expect(jsonBodies(fetchMock, "POST", PROFILES_PATH)).toEqual([
      {
        name: "Nouveau profil",
        options: {
          trimValues: true,
          normalizeEmptyValues: true,
          removeExactDuplicates: true,
          hasHeader: null,
        },
      },
    ]);
  });

  it("refuse d'enregistrer un profil sans nom", async () => {
    const fetchMock = mockConfigure();
    const user = userEvent.setup();
    renderConfigure();

    await user.click(await screen.findByRole("button", { name: "Enregistrer le profil" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Donnez un nom au profil avant de l'enregistrer.",
    );
    expect(jsonBodies(fetchMock, "POST", PROFILES_PATH)).toEqual([]);
  });

  it("garde la page et affiche l'erreur quand le lancement est refusé", async () => {
    mockConfigure({ run: errorResponse(409, "CONFLICT", "Les règles de ce fichier sont déjà figées.") });
    const user = userEvent.setup();
    renderConfigure();

    await user.click(await screen.findByRole("button", { name: "Lancer le nettoyage" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Les règles de ce fichier sont déjà figées.");
    expect(screen.getByRole("heading", { name: "Configurer le nettoyage" })).toBeInTheDocument();
  });

  it("laisse lancer le nettoyage quand l'aperçu est refusé : le traitement signalera le problème", async () => {
    const fetchMock = mockConfigure({
      preview: errorResponse(
        400,
        "MALFORMED_CSV",
        "Ligne 3 : nombre de colonnes incohérent (3 colonnes attendues).",
      ),
    });
    const user = userEvent.setup();
    renderConfigure();

    expect(await screen.findByText(/L'aperçu n'est pas disponible/)).toHaveTextContent(
      "Ligne 3 : nombre de colonnes incohérent",
    );
    await user.click(screen.getByRole("button", { name: "Lancer le nettoyage" }));

    expect(await screen.findByText("Suivi du job")).toBeInTheDocument();
    expect(jsonBodies(fetchMock, "POST", RUN_PATH)).toHaveLength(1);
  });

  it("ouvre directement le suivi quand le fichier a déjà été lancé", async () => {
    mockConfigure({ job: jobFixture({ status: "COMPLETED" }) });
    renderConfigure();

    expect(await screen.findByText("Suivi du job")).toBeInTheDocument();
  });
});
