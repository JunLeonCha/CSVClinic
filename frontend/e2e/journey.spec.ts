import { mkdtemp, readFile, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";

import { expect, test } from "@playwright/test";

import { MB, SAMPLE, csvWithRows, registerAndOpenImport } from "./support";

test("parcours complet : import, règles, rapport, export sécurisé, suppression", async ({ page }) => {
  await registerAndOpenImport(page);

  // 1. Importer
  await page.getByLabel(/Glissez votre fichier/).setInputFiles(SAMPLE);
  await page.getByRole("button", { name: "Importer le fichier" }).click();

  // 2. Configurer : aperçu et règles
  await expect(page.getByRole("heading", { name: "Configurer le nettoyage" })).toBeVisible();
  await expect(page.getByRole("table")).toContainText("Didier Roux");
  await page.getByRole("button", { name: "Lancer le nettoyage" }).click();

  // 3. Traiter : le worker met à jour la page sans rechargement
  await expect(page.getByText("Le nettoyage est terminé.")).toBeVisible({ timeout: 90_000 });

  // 4. Rapport avant/après (valeurs calculées à la main sur samples/clients_demo.csv)
  const report = page.getByRole("region", { name: "Rapport de nettoyage" });
  await expect(report.getByText("Lignes entrantes").locator("xpath=following-sibling::dd")).toHaveText("22");
  await expect(report.getByText("Lignes sortantes").locator("xpath=following-sibling::dd")).toHaveText("20");
  await expect(report.getByText("Doublons supprimés").locator("xpath=following-sibling::dd")).toHaveText("2");
  await expect(report.getByText("Cellules modifiées").locator("xpath=following-sibling::dd")).toHaveText("7");
  await expect(report.getByText("Formules neutralisées").locator("xpath=following-sibling::dd")).toHaveText("4");

  // Historique : le fichier y figure, ouvert depuis la liste
  await page.getByRole("link", { name: "Historique", exact: true }).click();
  await expect(page.getByRole("table")).toContainText("clients_demo.csv");
  await page.getByRole("link", { name: /Ouvrir clients_demo\.csv/ }).click();
  await expect(page.getByRole("region", { name: "Rapport de nettoyage" })).toBeVisible();

  // 5. Télécharger : export UTF-8 avec BOM, cellules dangereuses neutralisées
  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("link", { name: "Télécharger le fichier nettoyé" }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toBe("clients_demo-clean.csv");
  const exported = await readFile(await download.path(), "utf-8");
  expect(exported.startsWith("﻿reference,nom,ville,montant,statut,commentaire\n")).toBe(true);
  expect(exported).toContain("'=SOMME(A1:A2)");
  expect(exported).toContain("'@contact");
  expect(exported).toContain("C-004,Didier Roux,Lille,78.90,actif,relance prévue");

  // 6. Supprimer : confirmation explicite, puis retour à l'historique
  await page.getByRole("button", { name: "Supprimer le fichier" }).click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.getByRole("button", { name: "Supprimer définitivement" }).click();
  await expect(page.getByText("Le fichier et son rapport ont été supprimés.")).toBeVisible();
  await expect(page.getByText("Aucun fichier pour le moment")).toBeVisible();
});

test("un profil de règles s'applique au lancement, puis garde son historique", async ({ page }) => {
  await registerAndOpenImport(page);
  await page.getByLabel(/Glissez votre fichier/).setInputFiles(SAMPLE);
  await page.getByRole("button", { name: "Importer le fichier" }).click();
  await expect(page.getByRole("heading", { name: "Configurer le nettoyage" })).toBeVisible();

  // Les règles par défaut deviennent un profil ; le lancement reste rattaché à sa version 1.
  await page.getByLabel("Nom du profil").fill("Clients démo");
  await page.getByRole("button", { name: "Enregistrer le profil" }).click();
  await expect(page.getByText("Profil « Clients démo » enregistré (version 1).")).toBeVisible();
  await page.getByRole("button", { name: "Lancer le nettoyage" }).click();

  await expect(page.getByText("Le nettoyage est terminé.")).toBeVisible({ timeout: 90_000 });
  await expect(page.getByText("Profil : Clients démo (version 1)")).toBeVisible();

  // Historique : la version initiale, puis une nouvelle version quand une règle change.
  await page.getByRole("link", { name: "Historique des règles" }).click();
  await expect(page.getByRole("heading", { name: "Clients démo" })).toBeVisible();
  const versions = page.getByRole("list", {
    name: "Versions successives du profil, la plus récente en premier",
  });
  await expect(versions).toContainText("Version initiale");
  await page
    .getByRole("checkbox", { name: "Supprimer les espaces en début et en fin de cellule" })
    .uncheck();
  await page.getByRole("button", { name: "Enregistrer", exact: true }).click();
  await expect(page.getByText("Version 2 enregistrée.")).toBeVisible();
  await expect(versions).toContainText("espaces conservés");

  await page.getByRole("link", { name: "Profils", exact: true }).click();
  await expect(page.getByRole("cell", { name: "Clients démo", exact: true })).toBeVisible();
});

test("suit l'avancement du traitement, puis affiche le rapport sans rechargement", async ({ page }) => {
  await registerAndOpenImport(page);
  await page.getByLabel(/Glissez votre fichier/).setInputFiles(SAMPLE);
  await page.getByRole("button", { name: "Importer le fichier" }).click();
  await expect(page.getByRole("heading", { name: "Configurer le nettoyage" })).toBeVisible();

  // Vingt-deux lignes sont traitées plus vite que l'intervalle d'interrogation de la page : la
  // première réponse « en cours » est donc simulée une fois, le reste du suivi reste réel.
  let simulated = false;
  await page.route(/\/api\/v1\/csv\/jobs\/[^/?]+$/, async (route) => {
    if (simulated || route.request().method() !== "GET") {
      await route.continue();
      return;
    }
    simulated = true;
    const response = await route.fetch();
    const job = (await response.json()) as Record<string, unknown>;
    await route.fulfill({
      response,
      json: { ...job, status: "PROCESSING", processedRows: 11, report: null, downloadable: false },
    });
  });
  await page.getByRole("button", { name: "Lancer le nettoyage" }).click();

  await expect(page.getByText("Lignes traitées : 11 sur 22")).toBeVisible();
  await expect(page.getByRole("progressbar", { name: "Avancement du traitement" })).toHaveAttribute(
    "value",
    "11",
  );
  await expect(page.getByText("Le nettoyage est terminé.")).toBeVisible({ timeout: 90_000 });
  await expect(page.getByRole("region", { name: "Rapport de nettoyage" })).toBeVisible();
});

test("un CSV mal formé se termine en échec lisible (CA-03)", async ({ page }) => {
  const directory = await mkdtemp(path.join(tmpdir(), "csvclinic-e2e-"));
  const malformed = path.join(directory, "casse.csv");
  await writeFile(malformed, "a,b,c\n1,2,3\n4,5\n", "utf-8");
  await registerAndOpenImport(page);

  await page.getByLabel(/Glissez votre fichier/).setInputFiles(malformed);
  await page.getByRole("button", { name: "Importer le fichier" }).click();
  await page.getByRole("button", { name: "Lancer le nettoyage" }).click();

  await expect(page.getByText("Le traitement a échoué.")).toBeVisible({ timeout: 90_000 });
  await expect(page.getByText(/Ligne 3 : nombre de colonnes incohérent/)).toBeVisible();
});

test("un fichier de plus de 100 000 lignes est refusé par le serveur (CV-01)", async ({ page }) => {
  const directory = await mkdtemp(path.join(tmpdir(), "csvclinic-e2e-"));
  const tooLong = path.join(directory, "trop-long.csv");
  await writeFile(tooLong, csvWithRows(100_001), "utf-8");
  await registerAndOpenImport(page);

  await page.getByLabel(/Glissez votre fichier/).setInputFiles(tooLong);
  await page.getByRole("button", { name: "Importer le fichier" }).click();

  await expect(page.getByRole("alert")).toHaveText("Le fichier dépasse 100000 lignes de données.");
  await expect(page.getByRole("heading", { name: "Importer un fichier" })).toBeVisible();
});

test("un fichier de plus de 10 Mo est refusé avant tout envoi (CV-01)", async ({ page }) => {
  const directory = await mkdtemp(path.join(tmpdir(), "csvclinic-e2e-"));
  const tooHeavy = path.join(directory, "trop-lourd.csv");
  await writeFile(tooHeavy, Buffer.alloc(10 * MB + 1, "a"));
  await registerAndOpenImport(page);

  await page.getByLabel(/Glissez votre fichier/).setInputFiles(tooHeavy);

  await expect(page.getByRole("alert")).toHaveText("Le fichier dépasse la limite de 10 Mo.");
  await expect(page.getByRole("button", { name: "Importer le fichier" })).toBeDisabled();
});

test("un fichier qui n'est pas un CSV est refusé avant tout envoi", async ({ page }) => {
  const directory = await mkdtemp(path.join(tmpdir(), "csvclinic-e2e-"));
  const notCsv = path.join(directory, "notes.txt");
  await writeFile(notCsv, "pas un csv", "utf-8");
  await registerAndOpenImport(page);

  await page.getByLabel(/Glissez votre fichier/).setInputFiles(notCsv);

  await expect(page.getByRole("alert")).toHaveText("Seuls les fichiers .csv sont acceptés.");
  await expect(page.getByRole("button", { name: "Importer le fichier" })).toBeDisabled();
});
