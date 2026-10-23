/** Shared, accessible form pieces for the account pages. */
import { useId, useState, type InputHTMLAttributes } from "react";

export const inputClass =
  "w-full rounded-sm border border-paper/20 bg-ink-raised px-3 py-2 text-paper placeholder:text-paper-muted/60 focus-visible:border-brass focus-visible:outline-2 focus-visible:outline-brass aria-[invalid=true]:border-evidence";

interface FieldProps extends Omit<InputHTMLAttributes<HTMLInputElement>, "id"> {
  label: string;
  error?: string;
  hint?: string;
}

/** A labelled input whose error and hint are announced with it. */
export function Field({ label, error, hint, ...input }: FieldProps) {
  const id = useId();
  const described = [error ? `${id}-error` : null, hint ? `${id}-hint` : null].filter(Boolean).join(" ") || undefined;
  return (
    <div className="space-y-1">
      <label htmlFor={id} className="block text-sm text-paper">
        {label}
      </label>
      <input id={id} aria-invalid={error ? true : undefined} aria-describedby={described} className={inputClass} {...input} />
      {hint && (
        <p id={`${id}-hint`} className="text-xs text-paper-muted">
          {hint}
        </p>
      )}
      {error && (
        <p id={`${id}-error`} className="text-sm text-evidence">
          {error}
        </p>
      )}
    </div>
  );
}

/** Password input with a show/hide control. */
export function PasswordField(props: Omit<FieldProps, "type">) {
  const [visible, setVisible] = useState(false);
  return (
    <div className="space-y-1">
      <Field {...props} type={visible ? "text" : "password"} />
      <label className="flex items-center gap-2 text-xs text-paper-muted">
        <input type="checkbox" checked={visible} onChange={(e) => setVisible(e.target.checked)} />
        Show {props.label.toLowerCase()}
      </label>
    </div>
  );
}

export function FormError({ message }: { message: string | null }) {
  if (!message) return null;
  return (
    <p role="alert" className="rounded-sm border-l-2 border-evidence pl-3 text-sm text-paper">
      {message}
    </p>
  );
}

export const EMAIL_PATTERN = /^[^@\s]+@[^@\s]+\.[^@\s.]{2,}$/;
export const PASSWORD_MIN = 10;

/** Only same-site paths are accepted as a place to return to after signing in. */
export function safeNext(raw: string | null, fallback = "/account"): string {
  if (!raw || !raw.startsWith("/") || raw.startsWith("//") || raw.includes("\\")) return fallback;
  return raw;
}
