import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it } from "vitest";

import type { CleaningProfile } from "../../api/types";
import { SessionProvider } from "../../session/SessionContext";
import {
  authenticated,
  errorResponse,
  jsonBodies,
  jsonResponse,
  mockFetch,
  profileFixture,
} from "../../test/helpers";
import { ProfilesPage } from "./ProfilesPage";

function renderProfiles() {
  return render(
    <MemoryRouter initialEntries={["/profils"]}>
      <SessionProvider initialState={authenticated()}>
        <Routes>
          <Route path="/profils" element={<ProfilesPage />} />
          <Route path="/profils/:profileId" element={<p>Détail du profil</p>} />
        </Routes>
      </SessionProvider>
    </MemoryRouter>,
  );
}

function listing(items: CleaningProfile[]) {
  return jsonResponse({ items, page: 1, pageSize: 20, total: items.length });
}

describe("ProfilesPage", () => {
  it("explique qu'aucun profil n'existe encore", async () => {
    mockFetch(() => listing([]));
    renderProfiles();

    expect(await screen.findByText("Aucun profil pour le moment")).toBeInTheDocument();
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("liste les profils avec leur version et ouvre le détail", async () => {
    mockFetch(() => listing([profileFixture()]));
    const user = userEvent.setup();
    renderProfiles();

    expect(await screen.findByRole("cell", { name: "Clients standard" })).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "2" })).toBeInTheDocument();
    const open = screen.getByRole("link", { name: "Ouvrir Clients standard" });
    expect(open).toHaveAttribute("href", "/profils/profile-1");

    await user.click(open);
    expect(await screen.findByText("Détail du profil")).toBeInTheDocument();
  });

  it("crée un profil puis ouvre sa page", async () => {
    const fetchMock = mockFetch((_url, init) =>
      init.method === "POST"
        ? jsonResponse(profileFixture({ id: "profile-9", name: "Factures", version: 1 }), 201)
        : listing([]),
    );
    const user = userEvent.setup();
    renderProfiles();

    await screen.findByText("Aucun profil pour le moment");
    await user.type(screen.getByLabelText("Nom du profil"), "Factures");
    await user.click(screen.getByRole("button", { name: "Créer le profil" }));

    expect(await screen.findByText("Détail du profil")).toBeInTheDocument();
    expect(jsonBodies(fetchMock, "POST", "/api/v1/cleaning-profiles")).toEqual([
      {
        name: "Factures",
        options: {
          trimValues: true,
          normalizeEmptyValues: true,
          removeExactDuplicates: true,
          hasHeader: null,
        },
      },
    ]);
  });

  it("affiche l'erreur de validation sous le champ nom", async () => {
    mockFetch((_url, init) =>
      init.method === "POST"
        ? errorResponse(400, "VALIDATION_ERROR", "Certaines données sont invalides.", [
            { field: "name", message: "Le nom du profil est obligatoire." },
          ])
        : listing([]),
    );
    const user = userEvent.setup();
    renderProfiles();

    await screen.findByText("Aucun profil pour le moment");
    await user.click(screen.getByRole("button", { name: "Créer le profil" }));

    expect(await screen.findByText("Le nom du profil est obligatoire.")).toBeInTheDocument();
    expect(screen.getByLabelText("Nom du profil")).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByRole("alert")).toHaveTextContent("Certaines données sont invalides.");
  });
});
