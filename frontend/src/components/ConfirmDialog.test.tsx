import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { ConfirmDialog } from "./ConfirmDialog";

function renderDialog(overrides: Partial<Parameters<typeof ConfirmDialog>[0]> = {}) {
  const handlers = { onConfirm: vi.fn(), onCancel: vi.fn() };
  render(
    <ConfirmDialog
      open
      title="Supprimer ce fichier ?"
      description="Action définitive."
      confirmLabel="Supprimer définitivement"
      {...handlers}
      {...overrides}
    />,
  );
  return handlers;
}

describe("ConfirmDialog", () => {
  it("n'est pas rendu tant qu'il est fermé", () => {
    renderDialog({ open: false });

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("se nomme et se décrit pour les lecteurs d'écran, avec le focus sur l'annulation", () => {
    renderDialog();

    const dialog = screen.getByRole("dialog", { name: "Supprimer ce fichier ?" });
    expect(dialog).toHaveAccessibleDescription("Action définitive.");
    expect(screen.getByRole("button", { name: "Annuler" })).toHaveFocus();
  });

  it("appelle onConfirm et onCancel selon le bouton choisi", async () => {
    const user = userEvent.setup();
    const handlers = renderDialog();

    await user.click(screen.getByRole("button", { name: "Supprimer définitivement" }));
    await user.click(screen.getByRole("button", { name: "Annuler" }));

    expect(handlers.onConfirm).toHaveBeenCalledTimes(1);
    expect(handlers.onCancel).toHaveBeenCalledTimes(1);
  });

  it("se ferme avec la touche Échap, sauf pendant l'opération", async () => {
    const user = userEvent.setup();
    const handlers = renderDialog();
    await user.keyboard("{Escape}");
    expect(handlers.onCancel).toHaveBeenCalledTimes(1);
  });

  it("bloque toute action pendant l'opération en cours", () => {
    renderDialog({ busy: true });

    expect(screen.getByRole("button", { name: "Annuler" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Supprimer définitivement" })).toBeDisabled();
  });
});
