import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";

import { SAMPLE, capture, registerAndOpenImport } from "./support";

// Écran de téléphone : aucune page ne doit déborder en largeur. Le tableau d'aperçu défile dans
// son propre conteneur, il ne doit pas élargir la page.
test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });

async function expectNoHorizontalScroll(page: Page): Promise<void> {
  const widths = await page.evaluate(() => ({
    content: document.documentElement.scrollWidth,
    viewport: document.documentElement.clientWidth,
  }));
  expect(widths.content).toBeLessThanOrEqual(widths.viewport);
}

test("les écrans principaux tiennent sur un écran de téléphone", async ({ page }) => {
  await registerAndOpenImport(page);
  await expectNoHorizontalScroll(page);

  await page.getByLabel(/Glissez votre fichier/).setInputFiles(SAMPLE);
  await page.getByRole("button", { name: "Importer le fichier" }).click();
  await expect(page.getByRole("heading", { name: "Configurer le nettoyage" })).toBeVisible();
  await expectNoHorizontalScroll(page);
  await capture(page, "12-mobile-configurer");

  await page.getByRole("button", { name: "Lancer le nettoyage" }).click();
  await expect(page.getByText("Le nettoyage est terminé.")).toBeVisible({ timeout: 90_000 });
  await expectNoHorizontalScroll(page);

  await page.getByRole("link", { name: "Profils", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Profils de nettoyage" })).toBeVisible();
  await expectNoHorizontalScroll(page);
});
