"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
    applyActionCode,
    confirmPasswordReset,
    getAdditionalUserInfo,
    signInWithEmailLink,
    signOut,
    updatePassword,
    verifyPasswordResetCode,
} from "firebase/auth";
import { FirebaseError } from "firebase/app";
import { ArrowRight, Check, CircleCheck, Eye, EyeOff, Loader2, Lock, TriangleAlert } from "lucide-react";
import { auth } from "@/lib/firebase";
import { Button } from "@/components/ui/Button";
import Alert from "@/components/ui/Alert";
import { RESET_EMAIL_KEY } from "@/lib/emailLinks";

const MIN_LENGTH = 8;

const inputClass =
    "w-full min-h-12 rounded-2xl border border-line bg-white pl-11 pr-12 text-base outline-none transition-colors focus:border-brand focus:ring-1 focus:ring-brand";

export default function ResetPasswordForm() {
    const params = useSearchParams();
    const code = params.get("oobCode") ?? "";
    // Reset and confirm emails send sign-in links (see lib/emailLinks). For a reset the user
    // is signed in from it, then sets a new password; for a confirm, signing in is enough.
    const linkSignIn = params.get("mode") === "signIn";
    const confirming = linkSignIn && params.get("confirm") === "1";
    const verifying = params.get("mode") === "verifyEmail" || confirming;
    const started = useRef(false);
    const router = useRouter();
    const [status, setStatus] = useState<"checking" | "ready" | "invalid" | "done" | "verified" | "no-account">(code ? "checking" : "invalid");
    const [email, setEmail] = useState("");
    const [password, setPassword] = useState("");
    const [confirm, setConfirm] = useState("");
    const [show, setShow] = useState(false);
    const [saving, setSaving] = useState(false);
    const [error, setError] = useState("");

    useEffect(() => {
        if (!code || started.current) return;
        started.current = true; // a link works once, so don't run it twice in dev's double effect
        if (linkSignIn) {
            const address = window.localStorage.getItem(RESET_EMAIL_KEY) || params.get("email") || "";
            signInWithEmailLink(auth, address, window.location.href)
                .then(async (result) => {
                    window.localStorage.removeItem(RESET_EMAIL_KEY);
                    // A sign-in link creates an account if there wasn't one; undo that.
                    if (getAdditionalUserInfo(result)?.isNewUser) {
                        await result.user.delete().catch(() => signOut(auth));
                        setStatus("no-account");
                        return;
                    }
                    if (confirming) {
                        setStatus("verified");
                        sessionStorage.setItem("cg-email-verified", "1");
                        await signOut(auth);
                        setTimeout(() => router.replace("/login"), 1500);
                        return;
                    }
                    setEmail(result.user.email ?? address);
                    setStatus("ready");
                })
                .catch(() => setStatus("invalid"));
            return;
        }
        if (verifying) {
            applyActionCode(auth, code)
                .then(async () => {
                    setStatus("verified");
                    sessionStorage.setItem("cg-email-verified", "1");
                    if (auth.currentUser) await signOut(auth);
                    setTimeout(() => router.replace("/login"), 1500);
                })
                .catch(() => setStatus("invalid"));
            return;
        }
        verifyPasswordResetCode(auth, code)
            .then((address) => {
                setEmail(address);
                setStatus("ready");
            })
            .catch(() => setStatus("invalid"));
    }, [code, verifying, linkSignIn, confirming, params, router]);

    const longEnough = password.length >= MIN_LENGTH;
    const matches = password.length > 0 && password === confirm;

    async function handleSubmit(e: React.FormEvent) {
        e.preventDefault();
        if (!longEnough || !matches) return;
        setError("");
        setSaving(true);
        try {
            if (linkSignIn) {
                if (!auth.currentUser) throw new Error("signed out");
                await updatePassword(auth.currentUser, password);
                await signOut(auth);
            } else {
                await confirmPasswordReset(auth, code, password);
            }
            setStatus("done");
        } catch (err) {
            if (err instanceof FirebaseError && err.code === "auth/weak-password") setError("This password is too weak. Try a longer one.");
            else if (err instanceof FirebaseError && (err.code === "auth/expired-action-code" || err.code === "auth/invalid-action-code" || err.code === "auth/requires-recent-login")) setStatus("invalid");
            else setError("Something went wrong. Please try again.");
        }
        setSaving(false);
    }

    if (status === "checking") {
        return (
            <div className="flex flex-col items-center py-10 text-mute">
                <Loader2 size={26} className="animate-spin text-brand" />
                <p className="mt-3 text-sm">Checking your link…</p>
            </div>
        );
    }

    if (status === "verified") {
        return (
            <div className="w-full max-w-md animate-fade-up text-center">
                <span className="mx-auto grid size-14 place-items-center rounded-2xl bg-ok-bg text-ok animate-pop-in">
                    <CircleCheck size={28} />
                </span>
                <h1 className="mt-4 font-display text-2xl font-bold text-brand-dark">Email confirmed</h1>
                <p role="status" className="mt-2 text-sm text-slate-500">Thanks. Taking you to your log in...</p>
                <Link
                    href="/dashboard"
                    className="group mt-6 inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-2xl bg-brand-dark px-6 font-semibold text-white hover:bg-brand"
                >
                    Go to dashboard
                    <ArrowRight size={18} className="transition-transform group-hover:translate-x-1" />
                </Link>
            </div>
        );
    }

    if (status === "invalid" && verifying) {
        return (
            <div className="w-full max-w-md animate-fade-up text-center">
                <span className="mx-auto grid size-14 place-items-center rounded-2xl bg-warn-bg text-warn-solid">
                    <TriangleAlert size={26} />
                </span>
                <h1 className="mt-4 font-display text-2xl font-bold text-brand-dark">This link has expired</h1>
                <p className="mt-2 text-sm text-slate-500">Confirmation links work once. Log in and ask for a new one.</p>
                <Link
                    href="/verify-email"
                    className="mt-6 inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-2xl bg-brand-dark px-6 font-semibold text-white hover:bg-brand"
                >
                    Send a new link
                </Link>
            </div>
        );
    }

    if (status === "no-account") {
        return (
            <div className="w-full max-w-md animate-fade-up text-center">
                <span className="mx-auto grid size-14 place-items-center rounded-2xl bg-warn-bg text-warn-solid">
                    <TriangleAlert size={26} />
                </span>
                <h1 className="mt-4 font-display text-2xl font-bold text-brand-dark">No account for this email</h1>
                <p className="mt-2 text-sm text-slate-500">There is no ClauseGuard account with this email address. You can create one instead.</p>
                <Link
                    href="/register"
                    className="mt-6 inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-2xl bg-brand-dark px-6 font-semibold text-white hover:bg-brand"
                >
                    Create account
                </Link>
                <Link href="/login" className="mt-3 inline-flex min-h-11 items-center text-sm font-semibold text-brand hover:underline">
                    Back to log in
                </Link>
            </div>
        );
    }

    if (status === "invalid") {
        return (
            <div className="w-full max-w-md animate-fade-up text-center">
                <span className="mx-auto grid size-14 place-items-center rounded-2xl bg-warn-bg text-warn-solid">
                    <TriangleAlert size={26} />
                </span>
                <h1 className="mt-4 font-display text-2xl font-bold text-brand-dark">This link has expired</h1>
                <p className="mt-2 text-sm text-slate-500">Reset links work once and expire after a while. Ask for a new one and use the latest email.</p>
                <Link
                    href="/login?reset=1"
                    className="mt-6 inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-2xl bg-brand-dark px-6 font-semibold text-white hover:bg-brand"
                >
                    Send a new link
                </Link>
                <Link href="/login" className="mt-3 inline-flex min-h-11 items-center text-sm font-semibold text-brand hover:underline">
                    Back to log in
                </Link>
            </div>
        );
    }

    if (status === "done") {
        return (
            <div className="w-full max-w-md animate-fade-up text-center">
                <span className="mx-auto grid size-14 place-items-center rounded-2xl bg-ok-bg text-ok animate-pop-in">
                    <CircleCheck size={28} />
                </span>
                <h1 className="mt-4 font-display text-2xl font-bold text-brand-dark">Password updated</h1>
                <p className="mt-2 text-sm text-slate-500">You can now log in with your new password.</p>
                <Link
                    href="/login"
                    className="group mt-6 inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-2xl bg-brand-dark px-6 font-semibold text-white hover:bg-brand"
                >
                    Log in
                    <ArrowRight size={18} className="transition-transform group-hover:translate-x-1" />
                </Link>
            </div>
        );
    }

    return (
        <div className="w-full max-w-md">
            <div className="mb-6 text-center animate-fade-up">
                <h1 className="font-display text-2xl font-bold text-brand-dark">Set a new password</h1>
                <p className="mt-1 text-sm text-slate-500">
                    for <span className="font-semibold text-ink [overflow-wrap:anywhere]">{email}</span>
                </p>
            </div>

            {error && (
                <div className="mb-4">
                    <Alert tone="error">{error}</Alert>
                </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-4 animate-fade-up [animation-delay:120ms]">
                <div>
                    <label htmlFor="new-password" className="mb-1 block text-sm font-medium text-slate-700">
                        New password
                    </label>
                    <div className="relative">
                        <Lock size={18} className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-mute" />
                        <input
                            id="new-password"
                            type={show ? "text" : "password"}
                            value={password}
                            onChange={(e) => setPassword(e.target.value)}
                            autoComplete="new-password"
                            placeholder="Enter a new password"
                            required
                            className={inputClass}
                        />
                        <button
                            type="button"
                            onClick={() => setShow(!show)}
                            aria-label={show ? "Hide passwords" : "Show passwords"}
                            className="absolute right-0 top-0 grid size-12 cursor-pointer place-items-center text-slate-400 hover:text-slate-600"
                        >
                            {show ? <EyeOff size={18} /> : <Eye size={18} />}
                        </button>
                    </div>
                </div>

                <div>
                    <label htmlFor="confirm-password" className="mb-1 block text-sm font-medium text-slate-700">
                        Confirm new password
                    </label>
                    <div className="relative">
                        <Lock size={18} className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-mute" />
                        <input
                            id="confirm-password"
                            type={show ? "text" : "password"}
                            value={confirm}
                            onChange={(e) => setConfirm(e.target.value)}
                            autoComplete="new-password"
                            placeholder="Type it again"
                            required
                            className={inputClass}
                        />
                    </div>
                </div>

                <ul className="space-y-1.5 text-sm" aria-live="polite">
                    {[
                        { ok: longEnough, text: `At least ${MIN_LENGTH} characters` },
                        { ok: matches, text: "Both passwords match" },
                    ].map((rule) => (
                        <li key={rule.text} className={`flex items-center gap-2 transition-colors ${rule.ok ? "text-ok" : "text-mute"}`}>
                            <span className={`grid size-5 place-items-center rounded-full transition-colors ${rule.ok ? "bg-ok text-white" : "border border-line"}`}>
                                {rule.ok && <Check size={13} strokeWidth={3} />}
                            </span>
                            {rule.text}
                        </li>
                    ))}
                </ul>

                <Button type="submit" size="lg" className="w-full min-h-[45px] gap-2 active:scale-[0.98]" disabled={saving || !longEnough || !matches}>
                    {saving && <Loader2 size={18} className="animate-spin" />}
                    {saving ? "Saving…" : "Save new password"}
                </Button>
            </form>

            <p className="mt-6 text-center text-sm text-slate-500">
                Remembered it?{" "}
                <Link href="/login" className="font-semibold text-brand hover:underline">
                    Back to log in
                </Link>
            </p>
        </div>
    );
}