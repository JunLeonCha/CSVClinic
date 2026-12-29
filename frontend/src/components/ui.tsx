import { useId } from "react";
import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode, SelectHTMLAttributes } from "react";

import type { FieldError, JobStatus } from "../api/types";
import { STATUS_LABELS } from "../lib/format";

export type ButtonVariant = "primary" | "secondary" | "danger" | "ghost";

const BUTTON_BASE =
  "inline-flex items-center justify-center gap-2 rounded-xs px-5 py-2.5 text-sm font-medium tracking-wide transition-colors duration-150 disabled:cursor-not-allowed disabled:opacity-40";

const BUTTON_VARIANTS: Record<ButtonVariant, string> = {
  primary: "bg-ink text-paper hover:bg-accent",
  secondary: "border border-ink/25 bg-sheet text-ink hover:border-ink",
  danger: "bg-danger text-white hover:brightness-110",
  ghost: "underline decoration-line underline-offset-4 hover:decoration-ink",
};

/** Apparence d'un bouton, aussi pour les liens qui doivent ressembler à un bouton. */
export function buttonClassName(variant: ButtonVariant = "primary", className = ""): string {
  return `${BUTTON_BASE} ${BUTTON_VARIANTS[variant]} ${className}`;
}

export function Button({
  variant = "primary",
  className = "",
  type = "button",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: ButtonVariant }) {
  return <button type={type} className={buttonClassName(variant, className)} {...props} />;
}

export function LinkButton({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a href={href} className={buttonClassName("primary")}>
      {children}
    </a>
  );
}

interface FieldProps {
  label: string;
  name: string;
  error?: string | undefined;
  hint?: string | undefined;
  children: (ids: { inputId: string; describedBy: string | undefined; invalid: boolean }) => ReactNode;
}

/** Libellé, aide et erreur liés au champ par des identifiants (lecteurs d'écran). */
export function Field({ label, name, error, hint, children }: FieldProps) {
  const generatedId = useId();
  const inputId = `${name}-${generatedId}`;
  const hintId = hint ? `${inputId}-hint` : undefined;
  const errorId = error ? `${inputId}-error` : undefined;
  const describedBy = [hintId, errorId].filter(Boolean).join(" ") || undefined;
  return (
    <div className="space-y-2">
      <label htmlFor={inputId} className="block text-sm font-medium text-ink">
        {label}
      </label>
      {children({ inputId, describedBy, invalid: Boolean(error) })}
      {hint && !error ? (
        <p id={hintId} className="text-sm text-muted">
          {hint}
        </p>
      ) : null}
      {error ? (
        <p id={errorId} className="text-sm font-medium text-danger">
          {error}
        </p>
      ) : null}
    </div>
  );
}

const INPUT_BASE =
  "block w-full rounded-xs border bg-sheet px-3.5 py-2.5 text-ink placeholder:text-muted focus:border-accent focus:outline-none focus:ring-1 focus:ring-accent sm:text-sm";

export function TextInput({
  label,
  name,
  error,
  hint,
  ...props
}: InputHTMLAttributes<HTMLInputElement> & {
  label: string;
  name: string;
  error?: string | undefined;
  hint?: string | undefined;
}) {
  return (
    <Field label={label} name={name} error={error} hint={hint}>
      {({ inputId, describedBy, invalid }) => (
        <input
          id={inputId}
          name={name}
          aria-describedby={describedBy}
          aria-invalid={invalid || undefined}
          className={`${INPUT_BASE} ${invalid ? "border-danger" : "border-line"}`}
          {...props}
        />
      )}
    </Field>
  );
}

export function SelectInput({
  label,
  name,
  hint,
  children,
  ...props
}: SelectHTMLAttributes<HTMLSelectElement> & { label: string; name: string; hint?: string }) {
  return (
    <Field label={label} name={name} hint={hint}>
      {({ inputId, describedBy }) => (
        <select
          id={inputId}
          name={name}
          aria-describedby={describedBy}
          className={`${INPUT_BASE} border-line`}
          {...props}
        >
          {children}
        </select>
      )}
    </Field>
  );
}

export function Checkbox({
  label,
  hint,
  ...props
}: InputHTMLAttributes<HTMLInputElement> & { label: string; hint?: string }) {
  const generatedId = useId();
  const inputId = `checkbox-${generatedId}`;
  return (
    <div className="flex gap-4">
      <input
        id={inputId}
        type="checkbox"
        aria-describedby={hint ? `${inputId}-hint` : undefined}
        className="mt-1 size-4 shrink-0 accent-accent"
        {...props}
      />
      <div className="space-y-1">
        <label htmlFor={inputId} className="block text-sm font-medium text-ink">
          {label}
        </label>
        {hint ? (
          <p id={`${inputId}-hint`} className="text-sm leading-relaxed text-muted">
            {hint}
          </p>
        ) : null}
      </div>
    </div>
  );
}

export function FieldErrorList({ fields }: { fields: FieldError[] }) {
  if (fields.length === 0) {
    return null;
  }
  return (
    <ul className="list-disc space-y-1 pl-5 text-sm text-danger">
      {fields.map((item) => (
        <li key={`${item.field}-${item.message}`}>{item.message}</li>
      ))}
    </ul>
  );
}

export function fieldMessage(fields: FieldError[], name: string): string | undefined {
  return fields.find((item) => item.field === name)?.message;
}

type AlertTone = "error" | "success" | "info";

const ALERT_TONES: Record<AlertTone, string> = {
  error: "border-danger bg-danger-soft",
  success: "border-accent bg-accent-soft",
  info: "border-muted bg-sheet",
};

/** Les erreurs sont annoncées immédiatement (role=alert), le reste poliment (role=status). */
export function Alert({
  tone = "info",
  children,
}: {
  tone?: AlertTone;
  children: ReactNode;
}) {
  return (
    <div
      role={tone === "error" ? "alert" : "status"}
      className={`border-l-[3px] px-5 py-4 text-sm text-ink ${ALERT_TONES[tone]}`}
    >
      {children}
    </div>
  );
}

export function Spinner({ label = "Chargement en cours" }: { label?: string }) {
  return (
    <span role="status" className="inline-flex items-center gap-3 text-sm text-muted">
      <svg className="size-4 animate-spin text-accent" viewBox="0 0 24 24" aria-hidden="true">
        <circle cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="3" fill="none" className="opacity-20" />
        <path d="M22 12a10 10 0 0 1-10 10" stroke="currentColor" strokeWidth="3" fill="none" />
      </svg>
      {label}
    </span>
  );
}

export function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="border-y border-line py-20 text-center">
      <h2 className="font-display text-3xl text-ink">{title}</h2>
      {children ? <div className="mt-4 text-sm text-muted">{children}</div> : null}
    </div>
  );
}

const STATUS_DOTS: Record<JobStatus, string> = {
  UPLOADED: "border border-muted",
  QUEUED: "bg-caution",
  PROCESSING: "animate-pulse bg-accent",
  COMPLETED: "bg-accent",
  FAILED: "bg-danger",
};

/** Le libellé est textuel : la pastille colorée ne porte jamais seule l'information. */
export function StatusBadge({ status }: { status: JobStatus }) {
  return (
    <span className="inline-flex items-center gap-2.5 font-mono text-xs uppercase tracking-wider text-ink">
      <span aria-hidden="true" className={`size-2 rounded-full ${STATUS_DOTS[status]}`} />
      {STATUS_LABELS[status]}
    </span>
  );
}

export function Pagination({
  page,
  pageSize,
  total,
  onPageChange,
  disabled = false,
}: {
  page: number;
  pageSize: number;
  total: number;
  onPageChange: (page: number) => void;
  disabled?: boolean;
}) {
  const pageCount = Math.max(1, Math.ceil(total / pageSize));
  return (
    <nav aria-label="Pagination" className="flex items-center justify-between gap-4 border-t border-line pt-6 text-sm text-muted">
      <Button
        variant="secondary"
        disabled={disabled || page <= 1}
        onClick={() => onPageChange(page - 1)}
      >
        Précédent
      </Button>
      <span className="font-mono text-xs uppercase tracking-wider">
        Page {page} sur {pageCount}
      </span>
      <Button
        variant="secondary"
        disabled={disabled || page >= pageCount}
        onClick={() => onPageChange(page + 1)}
      >
        Suivant
      </Button>
    </nav>
  );
}

/** Marque du produit : un carré d'accent, puis le nom en serif. */
export function Wordmark() {
  return (
    <span className="inline-flex items-center gap-3 font-display text-2xl tracking-tight text-ink">
      <span aria-hidden="true" className="size-3 bg-accent" />
      CSVClinic
    </span>
  );
}

export function PageHeader({
  title,
  description,
  kicker,
}: {
  title: string;
  description?: string;
  kicker?: string;
}) {
  return (
    <header className="mb-14 border-b border-line pb-10">
      {kicker ? (
        <p className="font-mono text-xs uppercase tracking-[0.2em] text-accent">{kicker}</p>
      ) : null}
      <h1
        tabIndex={-1}
        className="mt-4 font-display text-4xl leading-tight tracking-tight text-ink [overflow-wrap:anywhere] focus:outline-none sm:text-5xl"
      >
        {title}
      </h1>
      {description ? (
        <p className="mt-5 max-w-2xl text-base leading-relaxed text-muted">{description}</p>
      ) : null}
    </header>
  );
}
