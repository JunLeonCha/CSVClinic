import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";

import { ApiError, errorMessage } from "../../api/client";
import { createProfile, listProfiles } from "../../api/endpoints";
import type { CleaningProfile, FieldError, Page } from "../../api/types";
import {
  Alert,
  Button,
  EmptyState,
  FieldErrorList,
  PageHeader,
  Pagination,
  Spinner,
  TextInput,
  fieldMessage,
} from "../../components/ui";
import type { FormSubmitEvent } from "../../lib/events";
import { formatDateTime } from "../../lib/format";
import { RulesFields } from "../rules/RulesFields";
import { DEFAULT_RULES, toOptions } from "../rules/rules";
import type { RulesFormValues } from "../rules/rules";

export const PROFILES_PAGE_SIZE = 20;

export function ProfilesPage() {
  const location = useLocation();
  const navigate = useNavigate();
  const notice = (location.state as { notice?: string } | null)?.notice ?? null;
  const [page, setPage] = useState(1);
  const [result, setResult] = useState<Page<CleaningProfile> | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [values, setValues] = useState<RulesFormValues>(DEFAULT_RULES);
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);
  const [createFields, setCreateFields] = useState<FieldError[]>([]);

  useEffect(() => {
    let active = true;
    listProfiles(page, PROFILES_PAGE_SIZE)
      .then((loaded) => {
        if (active) {
          setResult(loaded);
          setLoadError(null);
        }
      })
      .catch((error: unknown) => {
        if (active) {
          setLoadError(errorMessage(error));
        }
      });
    return () => {
      active = false;
    };
  }, [page]);

  async function onCreate(event: FormSubmitEvent) {
    event.preventDefault();
    if (creating) {
      return;
    }
    setCreating(true);
    setCreateError(null);
    setCreateFields([]);
    try {
      const created = await createProfile(name.trim(), toOptions(values));
      void navigate(`/profils/${created.id}`, {
        state: { notice: `Profil « ${created.name} » créé.` },
      });
    } catch (error) {
      setCreateError(errorMessage(error));
      setCreateFields(error instanceof ApiError ? error.fields : []);
      setCreating(false);
    }
  }

  return (
    <div>
      <PageHeader
        kicker="Profils"
        title="Profils de nettoyage"
        description="Des règles réutilisables pour vos imports. Chaque modification crée une version, et l'historique reste consultable."
      />
      <div className="space-y-6">
        {notice ? <Alert tone="success">{notice}</Alert> : null}
        {loadError ? <Alert tone="error">{loadError}</Alert> : null}
        {!result && !loadError ? <Spinner label="Chargement des profils" /> : null}
      </div>

      {result && result.total === 0 ? (
        <EmptyState title="Aucun profil pour le moment">
          Créez-en un ci-dessous, ou enregistrez les règles d'un import comme profil.
        </EmptyState>
      ) : null}

      {result && result.total > 0 ? (
        <div className="space-y-6">
          <div className="overflow-x-auto">
            <table className="min-w-full text-sm">
              <caption className="sr-only">Profils de nettoyage de votre espace</caption>
              <thead>
                <tr className="border-b border-ink">
                  <th scope="col" className="py-3 pr-6 text-left font-mono text-xs font-normal uppercase tracking-wider text-muted">
                    Nom
                  </th>
                  <th scope="col" className="py-3 pr-6 text-left font-mono text-xs font-normal uppercase tracking-wider text-muted">
                    Version
                  </th>
                  <th scope="col" className="py-3 pr-6 text-left font-mono text-xs font-normal uppercase tracking-wider text-muted">
                    Dernière modification
                  </th>
                  <th scope="col" className="py-3">
                    <span className="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {result.items.map((profile) => (
                  <tr key={profile.id} className="border-b border-line">
                    <td className="py-4 pr-6 font-display text-xl text-ink">{profile.name}</td>
                    <td className="py-4 pr-6 font-mono tabular-nums text-ink">{profile.version}</td>
                    <td className="whitespace-nowrap py-4 pr-6 text-muted">
                      {formatDateTime(profile.updatedAt)}
                    </td>
                    <td className="py-4 text-right">
                      <Link
                        to={`/profils/${profile.id}`}
                        className="font-medium text-ink underline decoration-accent decoration-2 underline-offset-4"
                      >
                        Ouvrir<span className="sr-only"> {profile.name}</span>
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pagination
            page={result.page}
            pageSize={result.pageSize}
            total={result.total}
            onPageChange={setPage}
          />
        </div>
      ) : null}

      <form
        onSubmit={onCreate}
        noValidate
        className="mt-20 space-y-12 border-t border-line pt-14"
        aria-labelledby="create-profile-title"
      >
        <h2 id="create-profile-title" className="font-display text-3xl text-ink">
          Nouveau profil
        </h2>
        {createError ? <Alert tone="error">{createError}</Alert> : null}
        <FieldErrorList fields={createFields.filter((item) => item.field !== "name")} />
        <div className="max-w-md">
          <TextInput
            label="Nom du profil"
            name="name"
            required
            maxLength={200}
            value={name}
            onChange={(event) => setName(event.target.value)}
            error={fieldMessage(createFields, "name")}
          />
        </div>
        <RulesFields values={values} onChange={setValues} disabled={creating} />
        <Button type="submit" disabled={creating} aria-busy={creating || undefined}>
          {creating ? "Création…" : "Créer le profil"}
        </Button>
      </form>
    </div>
  );
}
