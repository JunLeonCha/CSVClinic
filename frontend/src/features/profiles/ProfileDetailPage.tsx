import { useEffect, useState } from "react";
import { useLocation, useNavigate, useParams } from "react-router-dom";

import { ApiError, errorMessage } from "../../api/client";
import {
  deleteProfile,
  getProfile,
  listProfileVersions,
  updateProfile,
} from "../../api/endpoints";
import type { CleaningProfile, FieldError, Page, ProfileVersion } from "../../api/types";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import {
  Alert,
  Button,
  EmptyState,
  FieldErrorList,
  PageHeader,
  Spinner,
  TextInput,
  fieldMessage,
} from "../../components/ui";
import type { FormSubmitEvent } from "../../lib/events";
import { formatDateTime } from "../../lib/format";
import { RulesFields } from "../rules/RulesFields";
import { changedRules, describeRules, fromOptions, toOptions } from "../rules/rules";
import type { RulesFormValues } from "../rules/rules";

const HISTORY_PAGE_SIZE = 50;

export function ProfileDetailPage() {
  const params = useParams();
  const profileId = params.profileId ?? "";
  const location = useLocation();
  const navigate = useNavigate();
  const notice = (location.state as { notice?: string } | null)?.notice ?? null;
  const [profile, setProfile] = useState<CleaningProfile | null>(null);
  const [history, setHistory] = useState<Page<ProfileVersion> | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [values, setValues] = useState<RulesFormValues | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [saveFields, setSaveFields] = useState<FieldError[]>([]);
  const [saved, setSaved] = useState<string | null>(null);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    Promise.all([getProfile(profileId), listProfileVersions(profileId, 1, HISTORY_PAGE_SIZE)])
      .then(([loaded, versions]) => {
        if (!active) {
          return;
        }
        setProfile(loaded);
        setName(loaded.name);
        setValues(fromOptions(loaded.options));
        setHistory(versions);
        setLoadError(null);
      })
      .catch((error: unknown) => {
        if (active) {
          setLoadError(errorMessage(error));
        }
      });
    return () => {
      active = false;
    };
  }, [profileId, reloadKey]);

  if (loadError) {
    return <Alert tone="error">{loadError}</Alert>;
  }
  if (!profile || !values || !history) {
    return <Spinner label="Chargement du profil" />;
  }
  const currentVersion = profile.version;
  const currentValues = values;

  async function onSave(event: FormSubmitEvent) {
    event.preventDefault();
    if (saving) {
      return;
    }
    setSaving(true);
    setSaveError(null);
    setSaveFields([]);
    setSaved(null);
    try {
      const updated = await updateProfile(profileId, name.trim(), toOptions(currentValues));
      setSaved(
        updated.version > currentVersion
          ? `Version ${updated.version} enregistrée.`
          : "Nom mis à jour.",
      );
      setReloadKey((key) => key + 1);
    } catch (error) {
      setSaveError(errorMessage(error));
      setSaveFields(error instanceof ApiError ? error.fields : []);
    } finally {
      setSaving(false);
    }
  }

  async function confirmDelete() {
    setDeleting(true);
    setDeleteError(null);
    try {
      await deleteProfile(profileId);
      void navigate("/profils", {
        state: {
          notice: "Profil supprimé. Les fichiers déjà nettoyés gardent la trace de ses règles.",
        },
      });
    } catch (error) {
      setDeleteError(errorMessage(error));
      setDeleting(false);
    }
  }

  const versions = history.items;

  return (
    <div>
      <PageHeader
        kicker="Profil"
        title={profile.name}
        description={`Version ${profile.version} · modifiée le ${formatDateTime(profile.changedAt)}`}
      />
      <div className="space-y-6">
        {notice ? <Alert tone="success">{notice}</Alert> : null}
        {saved ? <Alert tone="success">{saved}</Alert> : null}
      </div>

      <form
        onSubmit={onSave}
        noValidate
        className="space-y-12"
        aria-labelledby="edit-profile-title"
      >
        <div className="space-y-3">
          <h2 id="edit-profile-title" className="font-display text-3xl text-ink">
            Modifier le profil
          </h2>
          <p className="text-sm leading-relaxed text-muted">
            Enregistrer de nouvelles règles crée une version. Un simple renommage n'en crée pas.
          </p>
        </div>
        {saveError ? <Alert tone="error">{saveError}</Alert> : null}
        <FieldErrorList fields={saveFields.filter((item) => item.field !== "name")} />
        <div className="max-w-md">
          <TextInput
            label="Nom du profil"
            name="name"
            required
            maxLength={200}
            value={name}
            onChange={(event) => setName(event.target.value)}
            error={fieldMessage(saveFields, "name")}
          />
        </div>
        <RulesFields values={values} onChange={setValues} disabled={saving} />
        <div>
          <Button type="submit" disabled={saving} aria-busy={saving || undefined}>
            {saving ? "Enregistrement…" : "Enregistrer"}
          </Button>
        </div>
      </form>

      <section
        aria-labelledby="history-title"
        className="mt-20 space-y-10 border-t border-line pt-14"
      >
        <h2 id="history-title" className="font-display text-3xl text-ink">
          Historique des règles
        </h2>
        {versions.length === 0 ? (
          <EmptyState title="Aucune version">Le profil n'a pas encore de version enregistrée.</EmptyState>
        ) : (
          <ol
            aria-label="Versions successives du profil, la plus récente en premier"
            className="border-l border-line"
          >
            {versions.map((entry, index) => {
              const previous = versions[index + 1];
              const summary = previous
                ? changedRules(previous.options, entry.options)
                : describeRules(entry.options);
              const description = previous
                ? summary.length > 0
                  ? summary.join(" · ")
                  : "Renommage seul"
                : `Version initiale : ${summary.join(" · ")}`;
              return (
                <li key={entry.version} className="relative pb-12 pl-10 last:pb-0">
                  <span
                    aria-hidden="true"
                    className={`absolute -left-[5px] top-2.5 size-2.5 rounded-full ${
                      index === 0 ? "bg-accent" : "bg-line"
                    }`}
                  />
                  <p className="font-display text-2xl text-ink">Version {entry.version}</p>
                  <p className="mt-2 font-mono text-xs uppercase tracking-wider text-muted">
                    {formatDateTime(entry.changedAt)} · {entry.changedByEmail}
                  </p>
                  <p className="mt-4 max-w-2xl text-sm leading-relaxed text-ink">{description}</p>
                </li>
              );
            })}
          </ol>
        )}
      </section>

      <section
        aria-labelledby="delete-profile-title"
        className="mt-20 flex flex-wrap items-center justify-between gap-8 border-t border-line pt-12"
      >
        <div className="space-y-2">
          <h2 id="delete-profile-title" className="font-display text-2xl text-ink">
            Supprimer ce profil
          </h2>
          <p className="text-sm text-muted">
            Les fichiers déjà lancés gardent son nom et son numéro de version.
          </p>
        </div>
        <Button
          variant="ghost"
          className="text-danger"
          onClick={() => setConfirmOpen(true)}
          disabled={deleting}
        >
          Supprimer le profil
        </Button>
      </section>
      {deleteError ? (
        <div className="mt-6">
          <Alert tone="error">{deleteError}</Alert>
        </div>
      ) : null}

      <ConfirmDialog
        open={confirmOpen}
        title="Supprimer ce profil ?"
        description="Le profil et son historique seront supprimés. Les fichiers déjà nettoyés gardent le nom et la version des règles utilisées."
        confirmLabel="Supprimer le profil"
        busy={deleting}
        onConfirm={confirmDelete}
        onCancel={() => setConfirmOpen(false)}
      />
    </div>
  );
}
