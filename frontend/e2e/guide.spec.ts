import { mkdtemp, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";

import { expect, test } from "@playwright/test";

import { PASSWORD, SAMPLE, capture, csvWithRows } from "./support";

// Parcours de documentation : il produit les captures du README. Il ne tourne que sur une pile
// fraîche, parce qu'il crée le compte de démonstration `analyste@example.com`.
test.skip(
  process.env.CAPTURE_SCREENSHOTS !== "1",
  "Parcours de documentation : lancer avec CAPTURE_SCREENSHOTS=1 sur une pile fraîche.",
);

test("guide d'utilisation pas à pas", async ({ page }) => {
  // 1. Créer un compte : l'espace est créé et son créateur en est l'administrateur.
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Connexion" })).toBeVisible();
  await page.getByRole("link", { name: "Créer un compte" }).click();
  await capture(page, "01-inscription");
  await page.getByLabel("Adresse e-mail").fill("analyste@example.com");
  await page.getByLabel(/Mot de passe/).fill(PASSWORD);
  await page.getByRole("button", { name: "Créer mon espace" }).click();
  await expect(page.getByRole("heading", { name: "Importer un fichier" })).toBeVisible();
  await capture(page, "02-importer");

  // 2. Limites : un fichier de plus de 100 000 lignes est refusé dès l'import.
  const directory = await mkdtemp(path.join(tmpdir(), "csvclinic-guide-"));
  const tooLong = path.join(directory, "trop-long.csv");
  await writeFile(tooLong, csvWithRows(100_001), "utf-8");
  await page.getByLabel(/Glissez votre fichier/).setInputFiles(tooLong);
  await page.getByRole("button", { name: "Importer le fichier" }).click();
  await expect(page.getByRole("alert")).toHaveText("Le fichier dépasse 100000 lignes de données.");
  await capture(page, "03-limites");

  // 3. Configurer : aperçu, règles, puis enregistrement des règles comme profil.
  await page.getByLabel(/Glissez votre fichier/).setInputFiles(SAMPLE);
  await page.getByRole("button", { name: "Importer le fichier" }).click();
  await expect(page.getByRole("heading", { name: "Configurer le nettoyage" })).toBeVisible();
  await page.getByLabel("Nom du profil").fill("Clients démo");
  await page.getByRole("button", { name: "Enregistrer le profil" }).click();
  await expect(page.getByText("Profil « Clients démo » enregistré (version 1).")).toBeVisible();
  await capture(page, "04-configurer");

  // 4. Lancer, puis lire le rapport : il indique le profil et sa version.
  await page.getByRole("button", { name: "Lancer le nettoyage" }).click();
  await expect(page.getByText("Le nettoyage est terminé.")).toBeVisible({ timeout: 90_000 });
  await expect(page.getByText("Profil : Clients démo (version 1)")).toBeVisible();
  await capture(page, "05-rapport");

  // 5. Historique des fichiers.
  await page.getByRole("link", { name: "Historique", exact: true }).click();
  await expect(page.getByRole("table")).toContainText("clients_demo.csv");
  await capture(page, "06-historique");

  // 6. Profils : une modification de règles crée une version 2 dans l'historique.
  await page.getByRole("link", { name: "Profils", exact: true }).click();
  await expect(page.getByRole("cell", { name: "Clients démo", exact: true })).toBeVisible();
  await capture(page, "07-profils");
  await page.getByRole("link", { name: "Ouvrir Clients démo" }).click();
  await page
    .getByRole("checkbox", { name: "Supprimer les espaces en début et en fin de cellule" })
    .uncheck();
  await page.getByRole("button", { name: "Enregistrer", exact: true }).click();
  await expect(page.getByText("Version 2 enregistrée.")).toBeVisible();
  await capture(page, "08-profil");

  // 7. Erreur : un fichier mal formé se termine en échec, avec la ligne fautive.
  const malformed = path.join(directory, "casse.csv");
  await writeFile(malformed, "a,b,c\n1,2,3\n4,5\n", "utf-8");
  await page.getByRole("link", { name: "Importer", exact: true }).click();
  await page.getByLabel(/Glissez votre fichier/).setInputFiles(malformed);
  await page.getByRole("button", { name: "Importer le fichier" }).click();
  await expect(page.getByRole("heading", { name: "Configurer le nettoyage" })).toBeVisible();
  await page.getByRole("button", { name: "Lancer le nettoyage" }).click();
  await expect(page.getByText("Le traitement a échoué.")).toBeVisible({ timeout: 90_000 });
  await capture(page, "09-echec");

  // 8. Supprimer : confirmation explicite. La suppression est annulée pour garder le fichier.
  await page.getByRole("link", { name: "Historique", exact: true }).click();
  await page.getByRole("link", { name: /Ouvrir clients_demo\.csv/ }).click();
  await page.getByRole("button", { name: "Supprimer le fichier" }).click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await capture(page, "10-suppression", { fullPage: false });
  await page.getByRole("button", { name: "Annuler" }).click();

  // 9. Espace : l'administrateur règle la rétention et gère les membres.
  await page.getByRole("link", { name: "Espace", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Rétention des fichiers" })).toBeVisible();
  await capture(page, "11-espace");
});
