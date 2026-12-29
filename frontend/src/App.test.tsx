import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";

import { AppRoutes } from "./App";
import { SessionProvider } from "./session/SessionContext";
import { authenticated, mockFetch, jsonResponse } from "./test/helpers";

function renderRoutes(path: string, session: Parameters<typeof SessionProvider>[0]["initialState"]) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <SessionProvider initialState={session}>
        <AppRoutes />
      </SessionProvider>
    </MemoryRouter>,
  );
}

describe("routage protégé", () => {
  it("renvoie un visiteur anonyme vers la connexion", () => {
    renderRoutes("/jobs", { status: "anonymous" });

    expect(screen.getByRole("heading", { name: "Connexion" })).toBeInTheDocument();
  });

  it("affiche l'espace de travail pour une session active", async () => {
    mockFetch((url) =>
      url.endsWith("/limits")
        ? jsonResponse({ maxUploadBytes: 5 * 1024 * 1024, maxDataRows: 100_000 })
        : jsonResponse({ items: [], page: 1, pageSize: 20, total: 0 }),
    );
    renderRoutes("/import", authenticated());

    expect(screen.getByRole("heading", { name: "Importer un fichier" })).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Navigation principale" })).toBeInTheDocument();
    // Les limites publiées par le serveur remplacent les seuils de repli : on attend leur affichage.
    expect(await screen.findByText(/5\.0 Mo maximum/)).toBeInTheDocument();
  });

  it("présente une page de repli pour une adresse inconnue", () => {
    renderRoutes("/n-existe-pas", authenticated());

    expect(screen.getByRole("heading", { name: "Page introuvable" })).toBeInTheDocument();
  });
});
