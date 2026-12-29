import { useEffect, useState } from "react";

import { ApiError, errorMessage } from "../../api/client";
import { addMember, listMembers, removeMember, updateRetention } from "../../api/endpoints";
import type { FieldError, Member, Page, Role, Workspace } from "../../api/types";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import type { FormSubmitEvent } from "../../lib/events";
import {
  Alert,
  Button,
  EmptyState,
  FieldErrorList,
  Pagination,
  PageHeader,
  SelectInput,
  Spinner,
  TextInput,
  fieldMessage,
} from "../../components/ui";
import { formatDateTime, ROLE_LABELS } from "../../lib/format";
import { useSession } from "../../session/SessionContext";

const MEMBERS_PAGE_SIZE = 20;
const RETENTION_OPTIONS = Array.from({ length: 24 }, (_, index) => index + 1);

export function WorkspacePage() {
  const { state } = useSession();
  if (state.status !== "authenticated") {
    return null;
  }
  const { session } = state;
  if (!session.workspace) {
    return (
      <EmptyState title="Aucun espace de travail">
        Votre compte n'est rattaché à aucun espace. Demandez à l'administrateur de votre compte de
        vous ajouter.
      </EmptyState>
    );
  }
  const isAdmin = session.role === "ADMIN";
  return (
    <div>
      <PageHeader kicker="Espace" title="Espace" description={session.workspace.name} />
      <RetentionSection workspace={session.workspace} isAdmin={isAdmin} />
      {isAdmin ? (
        <MembersSection currentUserId={session.user.id} />
      ) : (
        <div className="mt-20 border-t border-line pt-12">
          <Alert tone="info">
            Seul l'administrateur du compte peut modifier la rétention et gérer les membres.
          </Alert>
        </div>
      )}
    </div>
  );
}

function RetentionSection({ workspace, isAdmin }: { workspace: Workspace; isAdmin: boolean }) {
  const [hours, setHours] = useState(workspace.retentionHours);
  const [current, setCurrent] = useState(workspace.retentionHours);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fields, setFields] = useState<FieldError[]>([]);
  const [saved, setSaved] = useState(false);

  async function onSubmit(event: FormSubmitEvent) {
    event.preventDefault();
    if (pending) {
      return;
    }
    setPending(true);
    setError(null);
    setFields([]);
    setSaved(false);
    try {
      const updated = await updateRetention(hours);
      setCurrent(updated.retentionHours);
      setSaved(true);
    } catch (caught) {
      setError(errorMessage(caught));
      setFields(caught instanceof ApiError ? caught.fields : []);
    } finally {
      setPending(false);
    }
  }

  return (
    <section aria-labelledby="retention-title" className="space-y-8">
      <div className="space-y-3">
        <h2 id="retention-title" className="font-display text-3xl text-ink">
          Rétention des fichiers
        </h2>
        <p className="max-w-2xl text-sm leading-relaxed text-muted">
          Durée de conservation actuelle : {current} h. Les nouveaux fichiers suivent cette durée ; les
          fichiers existants gardent leur échéance.
        </p>
      </div>
      {isAdmin ? (
        <form onSubmit={onSubmit} noValidate className="flex flex-wrap items-end gap-6">
          <div className="w-52">
            <SelectInput
              label="Durée de conservation"
              name="retentionHours"
              value={hours}
              onChange={(event) => setHours(Number(event.target.value))}
            >
              {RETENTION_OPTIONS.map((option) => (
                <option key={option} value={option}>
                  {option} h
                </option>
              ))}
            </SelectInput>
          </div>
          <Button type="submit" disabled={pending} aria-busy={pending || undefined}>
            {pending ? "Enregistrement…" : "Enregistrer"}
          </Button>
          {saved ? <Alert tone="success">Rétention mise à jour.</Alert> : null}
          {error ? <Alert tone="error">{error}</Alert> : null}
          <FieldErrorList fields={fields.filter((item) => item.field !== "retentionHours")} />
          {fieldMessage(fields, "retentionHours") ? (
            <p role="alert" className="text-sm font-medium text-danger">
              {fieldMessage(fields, "retentionHours")}
            </p>
          ) : null}
        </form>
      ) : null}
    </section>
  );
}

function MembersSection({ currentUserId }: { currentUserId: string }) {
  const [page, setPage] = useState(1);
  const [reloadKey, setReloadKey] = useState(0);
  const [result, setResult] = useState<Page<Member> | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<Role>("ANALYST");
  const [adding, setAdding] = useState(false);
  const [addError, setAddError] = useState<string | null>(null);
  const [addFields, setAddFields] = useState<FieldError[]>([]);
  const [pendingRemoval, setPendingRemoval] = useState<Member | null>(null);
  const [removing, setRemoving] = useState(false);
  const [removeError, setRemoveError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    listMembers(page, MEMBERS_PAGE_SIZE)
      .then((loaded) => {
        if (active) {
          setResult(loaded);
          setLoadError(null);
        }
      })
      .catch((caught: unknown) => {
        if (active) {
          setLoadError(errorMessage(caught));
        }
      });
    return () => {
      active = false;
    };
  }, [page, reloadKey]);

  async function onAdd(event: FormSubmitEvent) {
    event.preventDefault();
    if (adding) {
      return;
    }
    setAdding(true);
    setAddError(null);
    setAddFields([]);
    try {
      await addMember(email.trim(), role);
      setEmail("");
      setReloadKey((key) => key + 1);
    } catch (caught) {
      setAddError(errorMessage(caught));
      setAddFields(caught instanceof ApiError ? caught.fields : []);
    } finally {
      setAdding(false);
    }
  }

  async function confirmRemoval() {
    if (!pendingRemoval) {
      return;
    }
    setRemoving(true);
    setRemoveError(null);
    try {
      await removeMember(pendingRemoval.userId);
      setPendingRemoval(null);
      setReloadKey((key) => key + 1);
    } catch (caught) {
      setRemoveError(errorMessage(caught));
    } finally {
      setRemoving(false);
    }
  }

  return (
    <section aria-labelledby="members-title" className="mt-20 space-y-10 border-t border-line pt-14">
      <h2 id="members-title" className="font-display text-3xl text-ink">
        Membres de l'espace
      </h2>

      <form
        onSubmit={onAdd}
        noValidate
        className="grid gap-6 md:grid-cols-[1fr_12rem_auto] md:items-end"
      >
        <TextInput
          label="Adresse e-mail d'un compte existant"
          name="memberEmail"
          type="email"
          autoComplete="off"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          error={fieldMessage(addFields, "email")}
        />
        <SelectInput
          label="Rôle"
          name="memberRole"
          value={role}
          onChange={(event) => setRole(event.target.value as Role)}
        >
          <option value="ANALYST">{ROLE_LABELS.ANALYST}</option>
          <option value="ADMIN">{ROLE_LABELS.ADMIN}</option>
        </SelectInput>
        <Button type="submit" disabled={adding || email.trim() === ""} aria-busy={adding || undefined}>
          {adding ? "Ajout…" : "Ajouter"}
        </Button>
        {addError ? (
          <div className="md:col-span-3">
            <Alert tone="error">{addError}</Alert>
          </div>
        ) : null}
        {addFields.length > 0 && !fieldMessage(addFields, "email") ? (
          <div className="md:col-span-3">
            <FieldErrorList fields={addFields} />
          </div>
        ) : null}
      </form>

      {loadError ? <Alert tone="error">{loadError}</Alert> : null}
      {!result && !loadError ? <Spinner label="Chargement des membres" /> : null}
      {removeError ? <Alert tone="error">{removeError}</Alert> : null}

      {result ? (
        <div className="space-y-6">
          <div className="overflow-x-auto">
            <table className="min-w-full text-sm">
              <caption className="sr-only">Membres de l'espace, par ordre d'arrivée</caption>
              <thead>
                <tr className="border-b border-ink">
                  <th scope="col" className="py-3 pr-6 text-left font-mono text-xs font-normal uppercase tracking-wider text-muted">
                    Adresse e-mail
                  </th>
                  <th scope="col" className="py-3 pr-6 text-left font-mono text-xs font-normal uppercase tracking-wider text-muted">
                    Rôle
                  </th>
                  <th scope="col" className="py-3 pr-6 text-left font-mono text-xs font-normal uppercase tracking-wider text-muted">
                    Arrivé le
                  </th>
                  <th scope="col" className="py-3">
                    <span className="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {result.items.map((member) => (
                  <tr key={member.userId} className="border-b border-line">
                    <td className="py-4 pr-6 font-mono text-ink">
                      {member.email}
                      {member.userId === currentUserId ? (
                        <span className="ml-3 font-sans text-muted">(vous)</span>
                      ) : null}
                    </td>
                    <td className="py-4 pr-6 text-ink">{ROLE_LABELS[member.role]}</td>
                    <td className="whitespace-nowrap py-4 pr-6 text-muted">{formatDateTime(member.joinedAt)}</td>
                    <td className="py-4 text-right">
                      <button
                        type="button"
                        onClick={() => setPendingRemoval(member)}
                        className="font-medium text-danger underline decoration-danger decoration-2 underline-offset-4"
                      >
                        Retirer<span className="sr-only"> {member.email}</span>
                      </button>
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

      <ConfirmDialog
        open={pendingRemoval !== null}
        title="Retirer ce membre ?"
        description={`${pendingRemoval?.email ?? ""} ne verra plus les fichiers de cet espace. Ses fichiers restent dans l'espace.`}
        confirmLabel="Retirer"
        busy={removing}
        onConfirm={confirmRemoval}
        onCancel={() => setPendingRemoval(null)}
      />
    </section>
  );
}
