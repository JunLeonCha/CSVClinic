import type { ApiErrorBody, FieldError } from "./types";

export const API_BASE = "/api/v1";

/** Erreur d'API lisible : code stable, message en français, champs à corriger le cas échéant. */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly requestId: string | undefined;
  readonly fields: FieldError[];

  constructor(
    status: number,
    code: string,
    message: string,
    requestId?: string,
    fields: FieldError[] = [],
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.requestId = requestId;
    this.fields = fields;
  }
}

// Jeton CSRF de la session courante. Gardé en mémoire uniquement : jamais dans le stockage local.
let csrfToken: string | null = null;

export function setCsrfToken(token: string | null): void {
  csrfToken = token;
}

const UNSAFE_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

export async function apiRequest<T>(
  path: string,
  options: { method?: string; body?: unknown } = {},
): Promise<T> {
  const method = options.method ?? "GET";
  const headers = new Headers({ Accept: "application/json" });
  let body: string | undefined;
  if (options.body !== undefined) {
    headers.set("Content-Type", "application/json");
    body = JSON.stringify(options.body);
  }
  if (UNSAFE_METHODS.has(method) && csrfToken) {
    headers.set("X-CSRF-Token", csrfToken);
  }

  const response = await fetch(`${API_BASE}${path}`, {
    method,
    headers,
    body,
    credentials: "same-origin",
  });
  if (!response.ok) {
    throw await toApiError(response);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

/** Envoie un formulaire multipart (import de fichier) avec le même jeton CSRF. */
export async function apiUpload<T>(path: string, form: FormData): Promise<T> {
  const headers = new Headers({ Accept: "application/json" });
  if (csrfToken) {
    headers.set("X-CSRF-Token", csrfToken);
  }
  const response = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers,
    body: form,
    credentials: "same-origin",
  });
  if (!response.ok) {
    throw await toApiError(response);
  }
  return (await response.json()) as T;
}

export function downloadUrl(jobId: string): string {
  return `${API_BASE}/csv/jobs/${jobId}/download`;
}

async function toApiError(response: Response): Promise<ApiError> {
  try {
    const parsed = (await response.json()) as ApiErrorBody;
    const { code, message, requestId, fields } = parsed.error;
    return new ApiError(response.status, code, message, requestId, fields ?? []);
  } catch {
    return new ApiError(
      response.status,
      "UNEXPECTED_RESPONSE",
      "Le serveur a répondu de façon inattendue. Réessayez.",
    );
  }
}

/** Message affichable pour une erreur quelconque (réseau compris). */
export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    return error.message;
  }
  return "Connexion impossible. Vérifiez votre réseau puis réessayez.";
}
