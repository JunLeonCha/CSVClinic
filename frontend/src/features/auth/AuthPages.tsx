import { useState } from "react";
import type { ReactNode } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";

import { ApiError, errorMessage } from "../../api/client";
import { login, register } from "../../api/endpoints";
import type { FieldError } from "../../api/types";
import type { FormSubmitEvent } from "../../lib/events";
import { Alert, Button, PageHeader, TextInput, Wordmark, fieldMessage } from "../../components/ui";
import { useSession } from "../../session/SessionContext";

const MIN_PASSWORD_LENGTH = 12;

const FOOTER_LINK = "font-medium text-ink underline decoration-accent decoration-2 underline-offset-4";

interface FormState {
  pending: boolean;
  error: string | null;
  fields: FieldError[];
}

const INITIAL_FORM_STATE: FormState = { pending: false, error: null, fields: [] };

function AuthCard({
  kicker,
  title,
  children,
  footer,
}: {
  kicker: string;
  title: string;
  children: ReactNode;
  footer: ReactNode;
}) {
  return (
    <div className="mx-auto max-w-md px-6 py-20">
      <div className="mb-20">
        <Wordmark />
      </div>
      <PageHeader kicker={kicker} title={title} />
      {children}
      <div className="mt-12 border-t border-line pt-6 text-sm text-muted">{footer}</div>
    </div>
  );
}

export function LoginPage() {
  const { state, signIn } = useSession();
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from ?? "/import";
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [form, setForm] = useState<FormState>(INITIAL_FORM_STATE);

  if (state.status === "authenticated") {
    return <Navigate to={from} replace />;
  }

  async function onSubmit(event: FormSubmitEvent) {
    event.preventDefault();
    if (form.pending) {
      return;
    }
    setForm({ pending: true, error: null, fields: [] });
    try {
      signIn(await login(email.trim(), password));
      void navigate(from, { replace: true });
    } catch (error) {
      setForm({
        pending: false,
        error: errorMessage(error),
        fields: error instanceof ApiError ? error.fields : [],
      });
    }
  }

  return (
    <AuthCard
      kicker="Accès"
      title="Connexion"
      footer={
        <>
          Pas encore de compte ?{" "}
          <Link className={FOOTER_LINK} to="/inscription">
            Créer un compte
          </Link>
        </>
      }
    >
      <form onSubmit={onSubmit} noValidate className="space-y-7" aria-describedby="login-summary">
        {form.error ? (
          <div id="login-summary">
            <Alert tone="error">{form.error}</Alert>
          </div>
        ) : null}
        <TextInput
          label="Adresse e-mail"
          name="email"
          type="email"
          autoComplete="email"
          required
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          error={fieldMessage(form.fields, "email")}
        />
        <TextInput
          label="Mot de passe"
          name="password"
          type="password"
          autoComplete="current-password"
          required
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          error={fieldMessage(form.fields, "password")}
        />
        <Button type="submit" className="w-full" disabled={form.pending} aria-busy={form.pending || undefined}>
          {form.pending ? "Connexion en cours…" : "Se connecter"}
        </Button>
      </form>
    </AuthCard>
  );
}

export function RegisterPage() {
  const { state, signIn } = useSession();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [form, setForm] = useState<FormState>(INITIAL_FORM_STATE);

  if (state.status === "authenticated") {
    return <Navigate to="/import" replace />;
  }

  async function onSubmit(event: FormSubmitEvent) {
    event.preventDefault();
    if (form.pending) {
      return;
    }
    if (password.length < MIN_PASSWORD_LENGTH) {
      setForm({
        pending: false,
        error: null,
        fields: [{ field: "password", message: `Au moins ${MIN_PASSWORD_LENGTH} caractères.` }],
      });
      return;
    }
    setForm({ pending: true, error: null, fields: [] });
    try {
      signIn(await register(email.trim(), password));
      void navigate("/import", { replace: true });
    } catch (error) {
      setForm({
        pending: false,
        error: errorMessage(error),
        fields: error instanceof ApiError ? error.fields : [],
      });
    }
  }

  const passwordError = fieldMessage(form.fields, "password");
  return (
    <AuthCard
      kicker="Nouveau compte"
      title="Créer un compte"
      footer={
        <>
          Vous avez déjà un compte ?{" "}
          <Link className={FOOTER_LINK} to="/connexion">
            Se connecter
          </Link>
        </>
      }
    >
      <form onSubmit={onSubmit} noValidate className="space-y-7">
        {form.error ? <Alert tone="error">{form.error}</Alert> : null}
        <TextInput
          label="Adresse e-mail"
          name="email"
          type="email"
          autoComplete="email"
          required
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          error={fieldMessage(form.fields, "email")}
        />
        <TextInput
          label="Mot de passe"
          name="password"
          type="password"
          autoComplete="new-password"
          required
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          hint={`${MIN_PASSWORD_LENGTH} caractères minimum.`}
          error={passwordError}
        />
        <Button type="submit" className="w-full" disabled={form.pending} aria-busy={form.pending || undefined}>
          {form.pending ? "Création en cours…" : "Créer mon espace"}
        </Button>
      </form>
    </AuthCard>
  );
}
