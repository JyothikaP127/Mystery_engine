import { useState, type FormEvent, type ReactNode } from "react";
import { Link, useNavigate } from "react-router";

import { DocumentTitle } from "../../app/DocumentTitle";
import { changePassword, DELETE_PHRASE, deleteAccount, revokeOtherSessions, updateProfile } from "../../api/auth";
import { ApiError, fieldErrors } from "../../api/http";
import { primaryButton, quietButton, secondaryButton } from "../../components/buttons";
import { ANONYMOUS, useAuth } from "../auth/AuthProvider";
import { Field, FormError, PASSWORD_MIN, PasswordField } from "../auth/forms";
import { RequireSignIn } from "./RequireSignIn";

const failure = (e: unknown, fallback: string) => (e instanceof ApiError ? e.message : fallback);

function Section({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return (
    <section aria-labelledby={id} className="rounded-sm border border-paper/15 p-5">
      <h2 id={id} className="font-display text-xl text-paper">
        {title}
      </h2>
      <div className="mt-4">{children}</div>
    </section>
  );
}

function Done({ message }: { message: string | null }) {
  if (!message) return null;
  return (
    <p role="status" className="rounded-sm border-l-2 border-verdigris pl-3 text-sm text-paper">
      {message}
    </p>
  );
}

export function SettingsPage() {
  return (
    <RequireSignIn>
      <DocumentTitle title="Settings" />
      <div className="mx-auto max-w-2xl space-y-6 px-4 py-10 sm:px-6">
        <div>
          <Link to="/account" className="font-mono text-xs uppercase tracking-[0.18em] text-paper-muted hover:text-brass">
            ← Your account
          </Link>
          <h1 className="mt-3 font-display text-4xl text-paper">Settings</h1>
        </div>
        <Profile />
        <Password />
        <Sessions />
        <DeleteAccount />
      </div>
    </RequireSignIn>
  );
}

function Profile() {
  const { user, updateUser } = useAuth();
  const [name, setName] = useState(user?.display_name ?? "");
  const [error, setError] = useState<string | undefined>();
  const [done, setDone] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (pending) return;
    setDone(null);
    if (!name.trim()) return setError("Enter a display name.");
    setError(undefined);
    setPending(true);
    try {
      const updated = await updateProfile(name);
      updateUser(updated);
      setName(updated.display_name);
      setDone("Display name saved.");
    } catch (err) {
      setError(fieldErrors(err).display_name ?? failure(err, "Your display name could not be saved."));
    } finally {
      setPending(false);
    }
  };

  return (
    <Section id="profile-heading" title="Profile">
      <dl className="space-y-2 text-sm">
        <div>
          <dt className="text-paper-muted">Email address</dt>
          <dd className="break-all text-paper">{user?.email}</dd>
        </div>
        <div>
          <dt className="text-paper-muted">Member since</dt>
          <dd className="text-paper">{user ? new Date(user.created_at).toLocaleDateString(undefined, { dateStyle: "long" }) : ""}</dd>
        </div>
      </dl>
      <form noValidate onSubmit={submit} className="mt-4 space-y-3">
        <Field label="Display name" value={name} error={error} maxLength={60} onChange={(e) => setName(e.target.value)} />
        <Done message={done} />
        <button type="submit" className={secondaryButton} disabled={pending}>
          {pending ? "Saving…" : "Save display name"}
        </button>
      </form>
      <p className="mt-3 text-xs text-paper-muted">Your email address cannot be changed yet.</p>
    </Section>
  );
}

function Password() {
  const { applySession, user } = useAuth();
  const [form, setForm] = useState({ current: "", next: "" });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (pending) return;
    setDone(null);
    setFormError(null);
    const local: Record<string, string> = {};
    if (!form.current) local.current_password = "Enter your current password.";
    if (form.next.length < PASSWORD_MIN) local.new_password = `Use at least ${PASSWORD_MIN} characters.`;
    setErrors(local);
    if (Object.keys(local).length) return;
    setPending(true);
    try {
      applySession(await changePassword(form.current, form.next)); // new session and CSRF token
      setForm({ current: "", next: "" });
      setDone("Password changed. You have been signed out on every other device.");
    } catch (err) {
      const fields = fieldErrors(err);
      setErrors(fields);
      if (!Object.keys(fields).length) setFormError(failure(err, "Your password could not be changed."));
    } finally {
      setPending(false);
    }
  };

  return (
    <Section id="password-heading" title="Password">
      <form noValidate onSubmit={submit} className="space-y-3">
        {/* Helps password managers pair the new password with the account. */}
        <input type="email" autoComplete="username" value={user?.email ?? ""} readOnly hidden />
        <PasswordField label="Current password" autoComplete="current-password" value={form.current} error={errors.current_password}
          maxLength={128} onChange={(e) => setForm({ ...form, current: e.target.value })} />
        <PasswordField label="New password" autoComplete="new-password" value={form.next} error={errors.new_password}
          maxLength={128} hint={`At least ${PASSWORD_MIN} characters.`} onChange={(e) => setForm({ ...form, next: e.target.value })} />
        <FormError message={formError} />
        <Done message={done} />
        <button type="submit" className={secondaryButton} disabled={pending}>
          {pending ? "Changing…" : "Change password"}
        </button>
      </form>
      <p className="mt-3 text-xs text-paper-muted">
        Forgotten passwords cannot be reset by email yet. Changing your password signs you out everywhere else.
      </p>
    </Section>
  );
}

function Sessions() {
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const run = async () => {
    setPending(true);
    setMessage(null);
    setError(null);
    try {
      const { revoked } = await revokeOtherSessions();
      setMessage(revoked === 0 ? "You were not signed in anywhere else." : `Signed out of ${revoked} other ${revoked === 1 ? "session" : "sessions"}.`);
    } catch (err) {
      setError(failure(err, "That did not work. Please try again."));
    } finally {
      setPending(false);
    }
  };
  return (
    <Section id="sessions-heading" title="Other devices">
      <p className="text-sm text-paper-muted">Sign out every browser and device except this one.</p>
      <div className="mt-3 space-y-3">
        <Done message={message} />
        <FormError message={error} />
        <button type="button" className={secondaryButton} onClick={run} disabled={pending}>
          {pending ? "Signing out…" : "Sign out other devices"}
        </button>
      </div>
    </Section>
  );
}

function DeleteAccount() {
  const { applySession } = useAuth();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [password, setPassword] = useState("");
  const [phrase, setPhrase] = useState("");
  const [error, setError] = useState<string | undefined>();
  const [formError, setFormError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const ready = phrase.trim().toLowerCase() === DELETE_PHRASE && password.length > 0;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!ready || pending) return;
    setPending(true);
    setError(undefined);
    setFormError(null);
    try {
      await deleteAccount(password);
      applySession(ANONYMOUS);
      navigate("/", { replace: true, state: { accountDeleted: true } });
    } catch (err) {
      const fields = fieldErrors(err);
      if (fields.password) setError(fields.password);
      else setFormError(failure(err, "Your account could not be deleted."));
      setPending(false);
    }
  };

  return (
    <Section id="delete-heading" title="Delete account">
      <p className="text-sm text-paper-muted">
        Deleting your account permanently removes your email address, display name, password hash, every session, your saved
        Arena and case progress, and your Mystery Lab drafts. Puzzles you already published stay published, and anonymous
        answer-check counts are kept. This cannot be undone.
      </p>
      {!open ? (
        <button type="button" className={`${quietButton} mt-4`} onClick={() => setOpen(true)}>
          Delete my account…
        </button>
      ) : (
        <form noValidate onSubmit={submit} className="mt-4 space-y-3">
          <PasswordField label="Your password" autoComplete="current-password" value={password} error={error} maxLength={128}
            onChange={(e) => setPassword(e.target.value)} />
          <Field label={`Type “${DELETE_PHRASE}” to confirm`} value={phrase} autoComplete="off" onChange={(e) => setPhrase(e.target.value)} />
          <FormError message={formError} />
          <div className="flex flex-wrap gap-3">
            <button type="submit" className={`${primaryButton} border-evidence bg-evidence`} disabled={!ready || pending}>
              {pending ? "Deleting…" : "Permanently delete my account"}
            </button>
            <button type="button" className={quietButton} onClick={() => setOpen(false)}>
              Cancel
            </button>
          </div>
        </form>
      )}
    </Section>
  );
}
