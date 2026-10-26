import { useState, type ChangeEvent, type FormEvent, type ReactNode } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";

import { useDocumentTitle } from "../../app/DocumentTitle";
import { login, register } from "../../api/auth";
import { ApiError, fieldErrors } from "../../api/http";
import { primaryButton } from "../../components/buttons";
import { useAuth } from "./AuthProvider";
import { EMAIL_PATTERN, Field, FormError, PASSWORD_MIN, PasswordField, safeNext } from "./forms";

type Errors = Record<string, string>;

function AlreadySignedIn() {
  const { user } = useAuth();
  return (
    <p className="mt-6 text-paper-muted">
      You are signed in as <span className="text-paper">{user?.display_name}</span>.{" "}
      <Link to="/account" className="text-brass hover:underline">
        Go to your account
      </Link>
      .
    </p>
  );
}

function Shell({ title, intro, children }: { title: string; intro: string; children: ReactNode }) {
  return (
    <div className="mx-auto max-w-md px-4 py-10 sm:px-6">
      <p className="font-mono text-xs uppercase tracking-[0.24em] text-brass">Your account</p>
      <h1 className="mt-3 font-display text-4xl text-paper">{title}</h1>
      <p className="mt-3 text-paper-muted">{intro}</p>
      {children}
    </div>
  );
}

const failure = (e: unknown, fallback: string) => (e instanceof ApiError ? e.message : fallback);

export function SignInPage() {
  const auth = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const next = safeNext(params.get("next"));
  useDocumentTitle("Sign in");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [errors, setErrors] = useState<Errors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (pending) return; // no duplicate submissions
    const local: Errors = {};
    if (!email.trim()) local.email = "Enter your email address.";
    if (!password) local.password = "Enter your password.";
    setErrors(local);
    setFormError(null);
    if (Object.keys(local).length) return;
    setPending(true);
    try {
      const state = await login({ email, password });
      auth.applySession(state); // signed in only once the server has said so
      navigate(next, { replace: true });
    } catch (e) {
      setErrors(fieldErrors(e));
      setFormError(failure(e, "Signing in failed. Please try again."));
      setPending(false);
    }
  };

  if (auth.status === "authenticated") {
    return (
      <Shell title="Sign in" intro="Pick up your puzzles and cases on any device.">
        <AlreadySignedIn />
      </Shell>
    );
  }
  return (
    <Shell title="Sign in" intro="Pick up your puzzles and cases on any device.">
      {auth.expired && (
        <p role="status" className="mt-4 rounded-sm border-l-2 border-brass pl-3 text-sm text-paper">
          Your session ended. Sign in again to keep saving.
        </p>
      )}
      <form noValidate onSubmit={submit} className="mt-6 space-y-4" aria-busy={pending}>
        <Field label="Email address" type="email" autoComplete="email" value={email} error={errors.email}
          onChange={(e) => setEmail(e.target.value)} maxLength={254} required />
        <PasswordField label="Password" autoComplete="current-password" value={password} error={errors.password}
          onChange={(e) => setPassword(e.target.value)} maxLength={128} required />
        <FormError message={formError} />
        <button type="submit" className={`${primaryButton} w-full`} disabled={pending}>
          {pending ? "Signing in…" : "Sign in"}
        </button>
      </form>
      <p className="mt-6 text-sm text-paper-muted">
        New here?{" "}
        <Link to={`/register${params.get("next") ? `?next=${encodeURIComponent(next)}` : ""}`} className="text-brass hover:underline">
          Create an account
        </Link>
        . You can also keep playing without one; progress is then saved in this browser only.
      </p>
      <p className="mt-2 text-xs text-paper-muted">
        Forgot your password? Password reset by email is not available yet, because this site does not send email.
      </p>
    </Shell>
  );
}

export function RegisterPage() {
  const auth = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const next = safeNext(params.get("next"));
  useDocumentTitle("Create an account");
  const [form, setForm] = useState({ email: "", display_name: "", password: "" });
  const [errors, setErrors] = useState<Errors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const set = (field: keyof typeof form) => (e: ChangeEvent<HTMLInputElement>) => setForm({ ...form, [field]: e.target.value });

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (pending) return;
    // Quick checks for usability; the server checks everything again.
    const local: Errors = {};
    if (!EMAIL_PATTERN.test(form.email.trim())) local.email = "Enter a valid email address, like name@example.com.";
    if (!form.display_name.trim()) local.display_name = "Enter a display name.";
    if (form.password.length < PASSWORD_MIN) local.password = `Use at least ${PASSWORD_MIN} characters.`;
    setErrors(local);
    setFormError(null);
    if (Object.keys(local).length) return;
    setPending(true);
    try {
      auth.applySession(await register(form));
      navigate(next, { replace: true });
    } catch (e) {
      setErrors(fieldErrors(e));
      setFormError(failure(e, "Your account could not be created. Please try again."));
      setPending(false);
    }
  };

  if (auth.status === "authenticated") {
    return (
      <Shell title="Create an account" intro="Save your progress and drafts to an account.">
        <AlreadySignedIn />
      </Shell>
    );
  }
  return (
    <Shell title="Create an account" intro="Save puzzle and case progress to your account and keep your Lab drafts in one place.">
      <form noValidate onSubmit={submit} className="mt-6 space-y-4" aria-busy={pending}>
        <Field label="Email address" type="email" autoComplete="email" value={form.email} error={errors.email}
          onChange={set("email")} maxLength={254} required />
        <Field label="Display name" autoComplete="nickname" value={form.display_name} error={errors.display_name}
          onChange={set("display_name")} maxLength={60} required hint="Shown on your account pages." />
        <PasswordField label="Password" autoComplete="new-password" value={form.password} error={errors.password}
          onChange={set("password")} maxLength={128} required
          hint={`At least ${PASSWORD_MIN} characters. A few unrelated words make a strong password.`} />
        <FormError message={formError} />
        <button type="submit" className={`${primaryButton} w-full`} disabled={pending}>
          {pending ? "Creating account…" : "Create account"}
        </button>
      </form>
      <p className="mt-6 text-sm text-paper-muted">
        Already have an account?{" "}
        <Link to={`/signin${params.get("next") ? `?next=${encodeURIComponent(next)}` : ""}`} className="text-brass hover:underline">
          Sign in
        </Link>
        .
      </p>
      <p className="mt-2 text-xs text-paper-muted">
        We store your email address, display name, and a one-way hash of your password. Nothing else.
      </p>
    </Shell>
  );
}
