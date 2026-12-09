"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { createPortal } from "react-dom";
import { Download, KeyRound, Loader2, Trash2, Database, SlidersHorizontal, TriangleAlert, User } from "lucide-react";
import Card from "@/components/ui/Card";
import Alert from "@/components/ui/Alert";
import LoadingState from "@/components/ui/LoadingState";
import ErrorState from "@/components/ui/ErrorState";
import { Button } from "@/components/ui/Button";
import { EmailAuthProvider, reauthenticateWithCredential, updatePassword } from "firebase/auth";
import { auth } from "@/lib/firebase";
import {
  deleteAllAnalyses,
  deleteMyAccount,
  errorMessage,
  exportMyData,
  getPreferences,
  getProfile,
  updatePreferences,
} from "@/lib/api";
import type { Preferences, UserProfile } from "@/lib/notice-types";
import { loadDefaultLeaseView, saveDefaultLeaseView, type ReviewView } from "@/lib/viewPreference";
import { cn } from "@/lib/cn";

export default function SettingsPage() {
  const router = useRouter();
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [prefs, setPrefs] = useState<Preferences | null>(null);
  const [loadError, setLoadError] = useState("");
  const [reloadKey, setReloadKey] = useState(0);

  const [saving, setSaving] = useState(false);
  const [busy, setBusy] = useState<"" | "export" | "leases" | "account">("");
  const [message, setMessage] = useState<{ tone: "success" | "error"; text: string; where: "prefs" | "data" | "account" } | null>(null);
  const [confirmText, setConfirmText] = useState("");
  const [askDeleteLeases, setAskDeleteLeases] = useState(false);
  const [closingDelete, setClosingDelete] = useState(false);
  const [askDeleteAccount, setAskDeleteAccount] = useState(false);
  const [closingAccount, setClosingAccount] = useState(false);
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmNewPassword, setConfirmNewPassword] = useState("");
  const [showPasswords, setShowPasswords] = useState(false);
  const [passwordLoading, setPasswordLoading] = useState(false);
  const [passwordMessage, setPasswordMessage] = useState<{ tone: "success" | "error"; text: string } | null>(null);

  const isNewPasswordValid = newPassword.length >= 8 && /[A-Z]/.test(newPassword) && /[0-9]/.test(newPassword);
  const [defaultView, setDefaultView] = useState<ReviewView>("summary");

  useEffect(() => {
    setDefaultView(loadDefaultLeaseView());
  }, []);

  useEffect(() => {
    let cancelled = false;
    Promise.all([getProfile(), getPreferences()])
      .then(([p, pr]) => {
        if (cancelled) return;
        setProfile(p);
        setPrefs(pr);
      })
      .catch((err) => !cancelled && setLoadError(errorMessage(err, "Your settings could not be loaded.")));
    return () => {
      cancelled = true;
    };
  }, [reloadKey]);

  function retry() {
    setLoadError("");
    setReloadKey((k) => k + 1);
  }

  function handleDefaultViewChange(view: ReviewView) {
    setDefaultView(view);
    saveDefaultLeaseView(view);
    setMessage({
      tone: "success",
      where: "prefs",
      text: `Default view updated: leases will now open in ${view === "summary" ? "Summary" : "Lease viewer"}.`,
    });
  }

  async function savePreference(changes: Partial<Preferences>) {
    if (!prefs) return;
    const previous = prefs;
    setPrefs({ ...prefs, ...changes });
    setSaving(true);
    setMessage(null);
    try {
      setPrefs(await updatePreferences(changes));
    } catch (err) {
      setPrefs(previous);
      setMessage({ tone: "error", where: "prefs", text: errorMessage(err, "Your preference wasn't saved.") });
    } finally {
      setSaving(false);
    }
  }

  async function handleExport() {
    setBusy("export");
    setMessage(null);
    try {
      const data = await exportMyData();
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `clauseguard-my-data-${new Date().toISOString().slice(0, 10)}.json`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setMessage({ tone: "error", where: "data", text: errorMessage(err, "Your data couldn't be exported.") });
    } finally {
      setBusy("");
    }
  }

  function closeDeleteLeases() {
    const done = () => {
      setAskDeleteLeases(false);
      setClosingDelete(false);
    };
    if (window.matchMedia("(max-width: 639px) and (prefers-reduced-motion: no-preference)").matches) {
      setClosingDelete(true);
      setTimeout(done, 250);
    } else done();
  }

  async function handleDeleteLeases() {
    closeDeleteLeases();
    setBusy("leases");
    setMessage(null);
    try {
      await deleteAllAnalyses();
      setMessage({ tone: "success", where: "data", text: "All your lease analyses and files were deleted." });
    } catch (err) {
      setMessage({ tone: "error", where: "data", text: errorMessage(err, "Your leases couldn't be deleted.") });
    } finally {
      setBusy("");
    }
  }

  function closeDeleteAccount() {
    const done = () => {
      setAskDeleteAccount(false);
      setClosingAccount(false);
      setConfirmText("");
    };
    if (window.matchMedia("(max-width: 639px) and (prefers-reduced-motion: no-preference)").matches) {
      setClosingAccount(true);
      setTimeout(done, 250);
    } else done();
  }

  async function handleDeleteAccount() {
    setBusy("account");
    setMessage(null);
    try {
      await deleteMyAccount();
      sessionStorage.setItem("cg-account-removed", "1");
      router.replace("/account-deleted");
    } catch (err) {
      closeDeleteAccount();
      setMessage({ tone: "error", where: "account", text: errorMessage(err, "Your account couldn't be deleted.") });
      setBusy("");
    }
  }

  const usesPassword = auth.currentUser?.providerData.some((p) => p.providerId === "password") ?? true;

  async function handleChangePassword(e: React.FormEvent) {
    e.preventDefault();
    setPasswordMessage(null);

    if (!isNewPasswordValid) {
      setPasswordMessage({
        tone: "error",
        text: "New password must be at least 8 characters and include an uppercase letter and a number.",
      });
      return;
    }

    if (newPassword !== confirmNewPassword) {
      setPasswordMessage({ tone: "error", text: "New passwords do not match." });
      return;
    }

    const user = auth.currentUser;
    if (!user || !user.email) {
      setPasswordMessage({ tone: "error", text: "User not logged in." });
      return;
    }

    setPasswordLoading(true);
    try {
      const credential = EmailAuthProvider.credential(user.email, currentPassword);
      await reauthenticateWithCredential(user, credential);
      await updatePassword(user, newPassword);

      setPasswordMessage({ tone: "success", text: "Password changed successfully." });
      setCurrentPassword("");
      setNewPassword("");
      setConfirmNewPassword("");
    } catch (err: unknown) {
      const code = (err as { code?: string })?.code;
      if (code === "auth/invalid-credential" || code === "auth/wrong-password") {
        setPasswordMessage({ tone: "error", text: "Current password is incorrect." });
      } else {
        setPasswordMessage({ tone: "error", text: "Failed to update password. Please try again." });
      }
    } finally {
      setPasswordLoading(false);
    }
  }

  return (
    <main className="mx-auto w-full max-w-3xl px-4 py-6 sm:px-6 sm:py-10">
      <h1 className="font-display text-3xl font-semibold tracking-tight text-brand-dark sm:text-4xl">Settings</h1>
      <p className="mt-2 text-lg text-mute">Your account, preferences and data.</p>

      {loadError ? (
        <div className="mt-6">
          <ErrorState message={loadError} onRetry={retry} />
        </div>
      ) : !profile || !prefs ? (
        <LoadingState label="Loading your settings…" />
      ) : (
        <div className="mt-6 space-y-5">
          <Card className="p-5 sm:p-6">
            <div className="flex items-center gap-2">
              <User size={20} className="text-brand" />
              <h2 className="text-lg font-semibold text-brand-dark">Account</h2>
            </div>
            <dl className="mt-3 grid gap-3 text-sm sm:grid-cols-2">
              <div>
                <dt className="text-mute">Name</dt>
                <dd className="font-medium text-ink">{profile.displayName || "—"}</dd>
              </div>
              <div>
                <dt className="text-mute">Email</dt>
                <dd className="font-medium text-ink [overflow-wrap:anywhere]">{profile.email}</dd>
              </div>
              <div>
                <dt className="text-mute">Member since</dt>
                <dd className="font-medium text-ink">
                  {new Date(profile.createdAt).toLocaleDateString("en-IE", { day: "numeric", month: "long", year: "numeric" })}
                </dd>
              </div>
            </dl>
          </Card>

          {usesPassword && (
            <Card className="p-5 sm:p-6">
              <div className="flex items-center gap-2">
                <KeyRound size={20} className="text-brand" />
                <h2 className="text-lg font-semibold text-brand-dark">Change password</h2>
              </div>
              <p className="mt-1 text-sm text-mute">Update the password used to sign in to your account.</p>

              {passwordMessage && (
                <div className="mt-4">
                  <Alert tone={passwordMessage.tone}>{passwordMessage.text}</Alert>
                </div>
              )}

              <form onSubmit={handleChangePassword} className="mt-4 space-y-3 max-w-md">
                <div>
                  <label className="block text-sm font-medium text-slate-700">Current password</label>
                  <input
                    type={showPasswords ? "text" : "password"}
                    value={currentPassword}
                    onChange={(e) => setCurrentPassword(e.target.value)}
                    required
                    className="mt-1 min-h-[45px] w-full rounded-xl border border-line px-3 text-base outline-none focus:border-brand sm:text-sm"
                  />
                </div>

                <div>
                  <label className="block text-sm font-medium text-slate-700">New password</label>
                  <input
                    type={showPasswords ? "text" : "password"}
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    placeholder="At least 8 characters (uppercase & number)"
                    required
                    className="mt-1 min-h-[45px] w-full rounded-xl border border-line px-3 text-base outline-none focus:border-brand sm:text-sm"
                  />
                </div>

                <div>
                  <label className="block text-sm font-medium text-slate-700">Confirm new password</label>
                  <input
                    type={showPasswords ? "text" : "password"}
                    value={confirmNewPassword}
                    onChange={(e) => setConfirmNewPassword(e.target.value)}
                    required
                    className="mt-1 min-h-[45px] w-full rounded-xl border border-line px-3 text-base outline-none focus:border-brand sm:text-sm"
                  />
                </div>

                <label className="flex min-h-11 cursor-pointer items-center gap-2.5 text-sm text-mute">
                  <input
                    type="checkbox"
                    checked={showPasswords}
                    onChange={(e) => setShowPasswords(e.target.checked)}
                    className="size-4 accent-brand"
                  />
                  Show passwords
                </label>

                <div className="pt-2">
                  <Button
                    type="submit"
                    className="w-full sm:w-auto"
                    disabled={passwordLoading || !currentPassword || !newPassword || !confirmNewPassword}
                  >
                    {passwordLoading ? "Updating…" : "Update password"}
                  </Button>
                </div>
              </form>
            </Card>
          )}

          <Card className="p-5 sm:p-6">
            <div className="flex items-center gap-2">
              <SlidersHorizontal size={20} className="text-brand" />
              <h2 className="text-lg font-semibold text-brand-dark">Preferences</h2>
            </div>

            <fieldset className="mt-4">
              <legend className="text-sm font-semibold text-brand-dark">
                When you open any lease, which view would you like to see first?
              </legend>
              <p className="mt-1 text-xs text-mute">
                Choose the default screen shown whenever you open an uploaded lease. You can still switch views anytime while reviewing.
              </p>
              <div className="mt-3 grid gap-3 sm:grid-cols-2">
                {[
                  {
                    value: "summary" as const,
                    label: "Summary",
                    badge: "Default",
                    hint: "Start with the overall score, key tenancy terms, and flagged clause cards.",
                  },
                  {
                    value: "lease" as const,
                    label: "Lease viewer",
                    badge: null,
                    hint: "Open directly into the page-by-page annotated lease document.",
                  },
                ].map(({ value, label, badge, hint }) => (
                  <label
                    key={value}
                    className={cn(
                      "flex cursor-pointer items-start gap-3 rounded-2xl border p-4 text-sm transition",
                      defaultView === value
                        ? "border-brand bg-brand-soft/40 shadow-xs"
                        : "border-line bg-white hover:bg-surface"
                    )}
                  >
                    <input
                      type="radio"
                      name="defaultLeaseView"
                      value={value}
                      checked={defaultView === value}
                      onChange={() => handleDefaultViewChange(value)}
                      className="mt-1 size-4 accent-brand shrink-0"
                    />
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-brand-dark">{label}</span>
                        {badge && (
                          <span className="rounded-full bg-brand-soft px-2 py-0.5 text-[11px] font-semibold text-brand">
                            {badge}
                          </span>
                        )}
                      </div>
                      <span className="mt-1 block text-xs leading-relaxed text-mute">{hint}</span>
                    </div>
                  </label>
                ))}
              </div>
            </fieldset>
            {message?.where === "prefs" && (
              <div className="mt-4">
                <Alert tone={message.tone}>{message.text}</Alert>
              </div>
            )}
          </Card>

          <Card className="p-5 sm:p-6">
            <div className="flex items-center gap-2">
              <Database size={20} className="text-brand" />
              <h2 className="text-lg font-semibold text-brand-dark">Your data</h2>
            </div>
            <p className="mt-1 text-sm text-mute">You can download or delete the data ClauseGuard holds about you.</p>
            <div className="mt-4 grid gap-3 sm:flex sm:flex-wrap">
              <Button variant="secondary" onClick={handleExport} disabled={busy !== ""} className="w-full sm:w-auto">
                {busy === "export" ? <Loader2 size={16} className="animate-spin" /> : <Download size={16} />}
                Download my data
              </Button>
              <Button variant="danger" onClick={() => setAskDeleteLeases(true)} disabled={busy !== ""} className="w-full sm:w-auto">
                {busy === "leases" ? <Loader2 size={16} className="animate-spin" /> : <Trash2 size={16} />}
                Delete all my leases
              </Button>
            </div>
            {message?.where === "data" && (
              <div className="mt-4">
                <Alert tone={message.tone}>{message.text}</Alert>
              </div>
            )}
          </Card>

          {askDeleteLeases &&
            createPortal(
              <div
                className="fixed inset-0 z-[80] flex animate-fade-in items-end justify-center bg-ink/40 sm:items-center sm:p-4"
                onClick={closeDeleteLeases}
                onKeyDown={(e) => e.key === "Escape" && closeDeleteLeases()}
              >
                <div
                  role="alertdialog"
                  aria-modal="true"
                  aria-labelledby="delete-leases-title"
                  aria-describedby="delete-leases-text"
                  onClick={(e) => e.stopPropagation()}
                  className={`w-full animate-pop-in rounded-t-3xl bg-white p-5 pb-6 shadow-2xl sm:max-w-md sm:rounded-3xl sm:p-6 ${closingDelete ? "max-sm:[animation:sheetDown_0.25s_ease-in_forwards]!" : "motion-safe:max-sm:[animation:sheetUp_0.32s_cubic-bezier(0.16,1,0.3,1)]!"}`}
                >
                  <span className="mx-auto mb-4 block h-1.5 w-10 rounded-full bg-line sm:hidden" aria-hidden />
                  <span className="grid size-12 place-items-center rounded-2xl bg-bad-bg text-bad">
                    <Trash2 size={22} aria-hidden />
                  </span>
                  <h2 id="delete-leases-title" className="mt-4 text-lg font-semibold text-brand-dark">
                    Delete all your leases?
                  </h2>
                  <p id="delete-leases-text" className="mt-1.5 text-sm text-mute">
                    This deletes every lease analysis and uploaded file. Your account stays. This can't be undone.
                  </p>
                  <div className="mt-6 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
                    <Button variant="secondary" autoFocus onClick={closeDeleteLeases} className="min-h-[45px]">
                      Cancel
                    </Button>
                    <button
                      type="button"
                      onClick={handleDeleteLeases}
                      className="inline-flex min-h-[45px] cursor-pointer items-center justify-center gap-2 rounded-xl bg-bad px-4 text-[15px] font-semibold text-white transition hover:bg-bad-solid active:scale-95"
                    >
                      <Trash2 size={16} aria-hidden />
                      Delete all leases
                    </button>
                  </div>
                </div>
              </div>,
              document.body,
            )}

          {askDeleteAccount &&
            createPortal(
              <div
                className="fixed inset-0 z-[80] flex animate-fade-in items-end justify-center bg-ink/40 sm:items-center sm:p-4"
                onClick={() => busy !== "account" && closeDeleteAccount()}
                onKeyDown={(e) => e.key === "Escape" && busy !== "account" && closeDeleteAccount()}
              >
                <div
                  role="alertdialog"
                  aria-modal="true"
                  aria-labelledby="delete-account-title"
                  aria-describedby="delete-account-text"
                  onClick={(e) => e.stopPropagation()}
                  className={`max-h-[90dvh] w-full animate-pop-in overflow-y-auto rounded-t-3xl bg-white p-5 pb-6 shadow-2xl sm:max-w-md sm:rounded-3xl sm:p-6 ${closingAccount ? "max-sm:[animation:sheetDown_0.25s_ease-in_forwards]!" : "motion-safe:max-sm:[animation:sheetUp_0.32s_cubic-bezier(0.16,1,0.3,1)]!"}`}
                >
                  <span className="mx-auto mb-4 block h-1.5 w-10 rounded-full bg-line sm:hidden" aria-hidden />
                  <span className="grid size-12 place-items-center rounded-2xl bg-bad-bg text-bad">
                    <TriangleAlert size={22} aria-hidden />
                  </span>
                  <h2 id="delete-account-title" className="mt-4 text-lg font-semibold text-brand-dark">
                    Delete your account?
                  </h2>
                  <div id="delete-account-text" className="mt-1.5 text-sm text-mute">
                    <p>This will permanently delete:</p>
                    <ul className="mt-2 list-disc space-y-1 pl-5 text-ink">
                      <li>all your leases and uploaded files</li>
                      <li>your notice checks, reports and timeline</li>
                      <li>your account and preferences</li>
                    </ul>
                    <p className="mt-3">This can&apos;t be undone.</p>
                  </div>

                  <label htmlFor="confirm-delete" className="mt-4 block text-sm font-medium text-ink">
                    Type <strong>DELETE</strong> to confirm
                  </label>
                  <input
                    id="confirm-delete"
                    value={confirmText}
                    onChange={(e) => setConfirmText(e.target.value)}
                    className="mt-2 min-h-[45px] w-full rounded-xl border border-line px-3 text-base"
                    autoComplete="off"
                  />

                  <div className="mt-6 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
                    <Button variant="secondary" autoFocus onClick={closeDeleteAccount} disabled={busy === "account"} className="min-h-[45px]">
                      Cancel
                    </Button>
                    <button
                      type="button"
                      onClick={handleDeleteAccount}
                      disabled={confirmText !== "DELETE" || busy !== ""}
                      className="inline-flex min-h-[45px] cursor-pointer items-center justify-center gap-2 rounded-xl bg-bad px-4 text-[15px] font-semibold text-white transition hover:bg-bad-solid active:scale-95 disabled:cursor-not-allowed disabled:opacity-50 disabled:active:scale-100"
                    >
                      {busy === "account" ? <Loader2 size={16} className="animate-spin" aria-hidden /> : <Trash2 size={16} aria-hidden />}
                      {busy === "account" ? "Deleting…" : "Delete my account"}
                    </button>
                  </div>
                </div>
              </div>,
              document.body,
            )}

          <Card className="border-bad-line p-5 sm:p-6">
            <div className="flex items-center gap-2">
              <TriangleAlert size={20} className="text-bad" />
              <h2 className="text-lg font-semibold text-bad">Delete account</h2>
            </div>
            <p className="mt-1 text-sm text-mute">
              This deletes your leases, notice checks, timeline and preferences, and closes your account. It can't be undone.
            </p>
            <Button variant="danger" onClick={() => setAskDeleteAccount(true)} disabled={busy !== ""} className="mt-4 w-full sm:w-auto">
              Delete my account
            </Button>
            {message?.where === "account" && (
              <div className="mt-4">
                <Alert tone={message.tone}>{message.text}</Alert>
              </div>
            )}
          </Card>
        </div>
      )}
    </main>
  );
}
