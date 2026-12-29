import { afterEach, describe, expect, it } from "vitest";

import { errorResponse, jsonResponse, mockFetch } from "../test/helpers";
import { ApiError, apiRequest, errorMessage, setCsrfToken } from "./client";

afterEach(() => {
  setCsrfToken(null);
});

describe("apiRequest", () => {
  it("renvoie le corps JSON d'une réponse réussie", async () => {
    mockFetch(() => jsonResponse({ ok: true }));

    await expect(apiRequest<{ ok: boolean }>("/health/live")).resolves.toEqual({ ok: true });
  });

  it("n'envoie le jeton CSRF que pour les méthodes non sûres", async () => {
    setCsrfToken("jeton-secret");
    const fetchMock = mockFetch(() => jsonResponse({}));

    await apiRequest("/csv/jobs");
    await apiRequest("/csv/jobs/1/run", { method: "POST", body: { trimValues: true } });

    const [, getInit] = fetchMock.mock.calls[0] ?? [];
    const [, postInit] = fetchMock.mock.calls[1] ?? [];
    expect(new Headers(getInit?.headers).has("X-CSRF-Token")).toBe(false);
    expect(new Headers(postInit?.headers).get("X-CSRF-Token")).toBe("jeton-secret");
    expect(postInit?.body).toBe(JSON.stringify({ trimValues: true }));
    expect(postInit?.credentials).toBe("same-origin");
  });

  it("transforme l'enveloppe d'erreur en ApiError typée", async () => {
    mockFetch(() =>
      errorResponse(400, "VALIDATION_ERROR", "Certaines données sont invalides.", [
        { field: "email", message: "Adresse e-mail invalide." },
      ]),
    );

    const error = await apiRequest("/auth/register", { method: "POST", body: {} }).catch(
      (caught: unknown) => caught,
    );

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({
      status: 400,
      code: "VALIDATION_ERROR",
      requestId: "req-test-123",
      fields: [{ field: "email", message: "Adresse e-mail invalide." }],
    });
  });

  it("gère une réponse sans corps JSON avec un message générique", async () => {
    mockFetch(() => new Response("<html>502</html>", { status: 502 }));

    const error = await apiRequest("/csv/jobs").catch((caught: unknown) => caught);

    expect(error).toMatchObject({ status: 502, code: "UNEXPECTED_RESPONSE" });
  });

  it("renvoie undefined pour une réponse 204", async () => {
    mockFetch(() => new Response(null, { status: 204 }));

    await expect(apiRequest<undefined>("/csv/jobs/1", { method: "DELETE" })).resolves.toBe(
      undefined,
    );
  });
});

describe("errorMessage", () => {
  it("affiche le message métier, ou un message réseau pour les autres erreurs", () => {
    expect(errorMessage(new ApiError(409, "CONFLICT", "Opération en conflit."))).toBe(
      "Opération en conflit.",
    );
    expect(errorMessage(new TypeError("Failed to fetch"))).toMatch(/Connexion impossible/);
  });
});
