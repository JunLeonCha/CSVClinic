import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it } from "vitest";

import type { CleaningOptions, Page, ProfileVersion } from "../../api/types";
import { SessionProvider } from "../../session/SessionContext";
import {
  authenticated,
  errorResponse,
  jsonBodies,
  jsonResponse,
  mockFetch,
  profileFixture,
  requestsTo,
} from "../../test/helpers";
import { ProfileDetailPage } from "./ProfileDetailPage";
import { ProfilesPage } from "./ProfilesPage";

const PROFILE_PATH = "/api/v1/cleaning-profiles/profile-1";

const V1: CleaningOptions = {
  trimValues: true,
  normalizeEmptyValues: true,
  removeExactDuplicates: true,
  hasHeader: null,
};

const V2: CleaningOptions = {
  trimValues: true,
  normalizeEmptyValues: true,
  removeExactDuplicates: false,
  hasHeader: true,
};

const HISTORY: Page<ProfileVersion> = {
  items: [
    { version: 2, options: V2, changedByEmail: "analyste@example.com", changedAt: "2026-01-02T12:00:00Z" },
    { version: 1, options: V1, changedByEmail: "analyste@example.com", changedAt: "2026-01-01T12:00:00Z" },
  ],
  page: 1,
  pageSize: 50,
  total: 2,
};

function renderDetail() {
  return render(
    <MemoryRouter initialEntries={["/profils/profile-1"]}>
      <SessionProvider initialState={authenticated()}>
        <Routes>
          <Route path="/profils/:profileId" element={<ProfileDetailPage />} />
          <Route path="/profils" element={<ProfilesPage />} />
        </Routes>
      </SessionProvider>
    </MemoryRouter>,
  );
}

/** Faux serveur de la page de profil : lecture, historique, modification et suppression. */
function mockDetail(overrides: { patchedVersion?: number; patch?: Response } = {}) {
  return mockFetch((url, init) => {
    if (init.method === "PATCH") {
      if (overrides.patch) {
        return overrides.patch;
      }
      const body = JSON.parse(init.body as string) as { name: string; options: CleaningOptions };
      return jsonResponse(
        profileFixture({ name: body.name, options: body.options, version: overrides.patchedVersion ?? 2 }),
      );
    }
    if (init.method === "DELETE") {
      return new Response(null, { status: 204 });
    }
    if (url === `${PROFILE_PATH}/versions?page=1&pageSize=50`) {
      return jsonResponse(HISTORY);
    }
    if (url === PROFILE_PATH) {
      return jsonResponse(profileFixture());
    }
    if (url.startsWith("/api/v1/cleaning-profiles?")) {
      return jsonResponse({ items: [], page: 1, pageSize: 20, total: 0 });
    }
    return jsonResponse({}, 404);
  });
}

describe("ProfileDetailPage", () => {
  it("affiche l'historique et décrit ce qui a changé d'une version à l'autre", async () => {
    mockDetail();
    renderDetail();

    const history = await screen.findByRole("list", {
      name: "Versions successives du profil, la plus récente en premier",
    });
    expect(within(history).getByText("doublons conservés · première ligne = en-tête")).toBeInTheDocument();
    expect(within(history).getByText(/^Version initiale : /)).toHaveTextContent("doublons supprimés");
  });

  it("enregistrer des règles modifiées crée une nouvelle version", async () => {
    const fetchMock = mockDetail({ patchedVersion: 3 });
    const user = userEvent.setup();
    renderDetail();

    await user.click(await screen.findByRole("checkbox", { name: "Supprimer les doublons stricts" }));
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));

    expect(await screen.findByText("Version 3 enregistrée.")).toBeInTheDocument();
    expect(jsonBodies(fetchMock, "PATCH", PROFILE_PATH)).toEqual([
      { name: "Clients standard", options: { ...V2, removeExactDuplicates: true } },
    ]);
  });

  it("un simple renommage ne crée pas de version", async () => {
    const fetchMock = mockDetail({ patchedVersion: 2 });
    const user = userEvent.setup();
    renderDetail();

    const name = await screen.findByLabelText("Nom du profil");
    await user.clear(name);
    await user.type(name, "Clients 2026");
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));

    expect(await screen.findByText("Nom mis à jour.")).toBeInTheDocument();
    expect(jsonBodies(fetchMock, "PATCH", PROFILE_PATH)).toEqual([{ name: "Clients 2026", options: V2 }]);
  });

  it("garde la saisie et affiche l'erreur quand le nom est déjà pris", async () => {
    mockDetail({
      patch: errorResponse(409, "PROFILE_NAME_TAKEN", "Un profil porte déjà ce nom dans votre espace."),
    });
    const user = userEvent.setup();
    renderDetail();

    const name = await screen.findByLabelText("Nom du profil");
    await user.clear(name);
    await user.type(name, "Doublon");
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Un profil porte déjà ce nom dans votre espace.",
    );
    expect(name).toHaveValue("Doublon");
  });

  it("supprime le profil après confirmation et revient à la liste avec un message", async () => {
    const fetchMock = mockDetail();
    const user = userEvent.setup();
    renderDetail();

    await user.click(await screen.findByRole("button", { name: "Supprimer le profil" }));
    const dialog = screen.getByRole("dialog", { name: "Supprimer ce profil ?" });
    await user.click(within(dialog).getByRole("button", { name: "Supprimer le profil" }));

    expect(
      await screen.findByText("Profil supprimé. Les fichiers déjà nettoyés gardent la trace de ses règles."),
    ).toBeInTheDocument();
    expect(requestsTo(fetchMock, "DELETE", PROFILE_PATH)).toHaveLength(1);
  });
});
