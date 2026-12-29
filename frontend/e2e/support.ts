import { mkdir } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { expect } from "@playwright/test";
import type { Page } from "@playwright/test";

const HERE = path.dirname(fileURLToPath(import.meta.url));

export const SAMPLE = path.resolve(HERE, "../../samples/clients_demo.csv");
export const SCREENSHOTS = path.resolve(HERE, "../../docs/screenshots");
export const PASSWORD = "mot-de-passe-e2e-123";
export const MB = 1024 * 1024;

export function uniqueEmail(): string {
  return `e2e-${Date.now()}-${Math.random().toString(36).slice(2, 8)}@example.com`;
}

/**
 * Capture d'écran pour la documentation, produite seulement avec CAPTURE_SCREENSHOTS=1.
 * Pleine page par défaut ; une fenêtre seule pour un écran à superposition (position fixe),
 * que la pleine page déforme.
 */
export async function capture(
  page: Page,
  name: string,
  options: { fullPage?: boolean } = {},
): Promise<void> {
  if (process.env.CAPTURE_SCREENSHOTS !== "1") {
    return;
  }
  await mkdir(SCREENSHOTS, { recursive: true });
  await page.screenshot({
    path: path.join(SCREENSHOTS, `${name}.png`),
    fullPage: options.fullPage ?? true,
  });
}

export async function registerAndOpenImport(page: Page): Promise<void> {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Connexion" })).toBeVisible();
  await page.getByRole("link", { name: "Créer un compte" }).click();
  await page.getByLabel("Adresse e-mail").fill(uniqueEmail());
  await page.getByLabel(/Mot de passe/).fill(PASSWORD);
  await page.getByRole("button", { name: "Créer mon espace" }).click();
  await expect(page.getByRole("heading", { name: "Importer un fichier" })).toBeVisible();
}

/** CSV UTF-8 de `dataRows` lignes de données, sous un en-tête. */
export function csvWithRows(dataRows: number): string {
  const lines = ["reference,nom,ville"];
  for (let index = 1; index <= dataRows; index += 1) {
    lines.push(`R-${index},Client ${index},Paris`);
  }
  return `${lines.join("\n")}\n`;
}
