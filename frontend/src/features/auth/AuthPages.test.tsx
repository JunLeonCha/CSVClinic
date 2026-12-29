import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it } from "vitest";

import { SessionProvider } from "../../session/SessionContext";
import { errorResponse, jsonResponse, mockFetch } from "../../test/helpers";
import { LoginPage, RegisterPage } from "./AuthPages";

function renderAuth(path: "/connexion" | "/inscription") {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <SessionProvider initialState={{ status: "anonymous" }}>
        <Routes>
          <Route path="/connexion" element={<LoginPage />} />
          <Route path="/inscription" element={<RegisterPage />} />
          <Route path="/import" element={<p>Espace connecté</p>} />
        </Routes>
      </SessionProvider>
    </MemoryRouter>,
  );
}

describe("LoginPage", () => {
  it("affiche un message générique lorsque les identifiants sont refusés", async () => {
    mockFetch(() => errorResponse(401, "INVALID_CREDENTIALS", "E-mail ou mot de passe incorrect."));
    const user = userEvent.setup();
    renderAuth("/connexion");

    await user.type(screen.getByLabelText("Adresse e-mail"), "alice@example.com");
    await user.type(screen.getByLabelText("Mot de passe"), "mauvais-mot-de-passe");
    await user.click(screen.getByRole("button", { name: "Se connecter" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "E-mail ou mot de passe incorrect.",
    );
    expect(screen.getByLabelText("Mot de passe")).toHaveValue("mauvais-mot-de-passe");
  });

  it("ouvre l'espace après une connexion réussie", async () => {
    mockFetch(() =>
      jsonResponse({
        user: { id: "u1", email: "alice@example.com" },
        workspace: { id: "w1", name: "Espace", retentionHours: 24 },
        role: "ADMIN",
        csrfToken: "csrf",
      }),
    );
    const user = userEvent.setup();
    renderAuth("/connexion");

    await user.type(screen.getByLabelText("Adresse e-mail"), "alice@example.com");
    await user.type(screen.getByLabelText("Mot de passe"), "mot-de-passe-long-1");
    await user.click(screen.getByRole("button", { name: "Se connecter" }));

    expect(await screen.findByText("Espace connecté")).toBeInTheDocument();
  });
});

describe("RegisterPage", () => {
  it("refuse un mot de passe trop court sans appeler l'API", async () => {
    const fetchMock = mockFetch(() => jsonResponse({}, 500));
    const user = userEvent.setup();
    renderAuth("/inscription");

    await user.type(screen.getByLabelText("Adresse e-mail"), "alice@example.com");
    await user.type(screen.getByLabelText(/Mot de passe/), "court");
    await user.click(screen.getByRole("button", { name: "Créer mon espace" }));

    expect(await screen.findByText("Au moins 12 caractères.")).toBeInTheDocument();
    expect(screen.getByLabelText(/Mot de passe/)).toHaveAttribute("aria-invalid", "true");
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("rattache les erreurs serveur au bon champ", async () => {
    mockFetch(() =>
      errorResponse(409, "EMAIL_ALREADY_REGISTERED", "Un compte existe déjà avec cette adresse.", [
        { field: "email", message: "Un compte existe déjà avec cette adresse." },
      ]),
    );
    const user = userEvent.setup();
    renderAuth("/inscription");

    await user.type(screen.getByLabelText("Adresse e-mail"), "alice@example.com");
    await user.type(screen.getByLabelText(/Mot de passe/), "mot-de-passe-long-1");
    await user.click(screen.getByRole("button", { name: "Créer mon espace" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Un compte existe déjà");
  });
});
