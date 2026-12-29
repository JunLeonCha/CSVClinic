import { Checkbox, SelectInput } from "../../components/ui";
import type { HeaderChoice, RulesFormValues } from "./rules";

interface RulesFieldsProps {
  values: RulesFormValues;
  onChange: (values: RulesFormValues) => void;
  detectedHeader?: boolean | undefined;
  disabled?: boolean;
}

/** Champs des règles de nettoyage, partagés par la configuration d'un job et les profils. */
export function RulesFields({ values, onChange, detectedHeader, disabled = false }: RulesFieldsProps) {
  function update<K extends keyof RulesFormValues>(key: K, value: RulesFormValues[K]) {
    onChange({ ...values, [key]: value });
  }

  const detected =
    detectedHeader === undefined
      ? ""
      : `Détection automatique : ${detectedHeader ? "un en-tête a été détecté" : "aucun en-tête n'a été détecté"}.`;

  return (
    <fieldset className="space-y-9" disabled={disabled}>
      <legend className="mb-9 font-display text-3xl text-ink">Règles à appliquer</legend>
      <Checkbox
        label="Supprimer les espaces en début et en fin de cellule"
        hint="Par exemple « Alice  » devient « Alice »."
        checked={values.trimValues}
        onChange={(event) => update("trimValues", event.target.checked)}
      />
      <Checkbox
        label="Harmoniser les valeurs vides"
        hint="« N/A », « null » et les cellules blanches deviennent des cellules vides."
        checked={values.normalizeEmptyValues}
        onChange={(event) => update("normalizeEmptyValues", event.target.checked)}
      />
      <Checkbox
        label="Supprimer les doublons stricts"
        hint="Lignes identiques sur toutes les colonnes, après nettoyage. La première occurrence est conservée."
        checked={values.removeExactDuplicates}
        onChange={(event) => update("removeExactDuplicates", event.target.checked)}
      />
      <div className="max-w-md">
        <SelectInput
          label="Première ligne"
          name="headerChoice"
          hint={detected || undefined}
          value={values.headerChoice}
          onChange={(event) => update("headerChoice", event.target.value as HeaderChoice)}
        >
          <option value="auto">Détection automatique</option>
          <option value="yes">C'est un en-tête</option>
          <option value="no">Ce sont des données</option>
        </SelectInput>
      </div>
    </fieldset>
  );
}
