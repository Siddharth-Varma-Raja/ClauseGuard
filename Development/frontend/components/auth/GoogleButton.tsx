"use client";

import Link from "next/link";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { GoogleAuthProvider, getAdditionalUserInfo, signInWithPopup } from "firebase/auth";
import { FirebaseError } from "firebase/app";
import { auth } from "@/lib/firebase";
import { startOnboarding } from "@/components/GuidedTour";

function googleError(err: unknown) {
    const code = err instanceof FirebaseError ? err.code : "";
    if (code === "auth/popup-closed-by-user" || code === "auth/cancelled-popup-request") return "";
    if (code === "auth/popup-blocked") return "Your browser blocked the Google window. Allow pop-ups for this site and try again.";
    if (code === "auth/account-exists-with-different-credential") return "This email is already used with a password. Log in with your email and password instead.";
    if (code === "auth/network-request-failed") return "We couldn't connect. Check your internet connection and try again.";
    return "We couldn't sign you in with Google. Please try again.";
}

export default function GoogleButton({ showTerms = false }: { showTerms?: boolean }) {
    const router = useRouter();
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState("");

    async function signIn() {
        setError("");
        setBusy(true);
        try {
            const result = await signInWithPopup(auth, new GoogleAuthProvider());
            if (getAdditionalUserInfo(result)?.isNewUser) startOnboarding(result.user.uid);
            router.replace("/dashboard");
        } catch (err) {
            setError(googleError(err));
            setBusy(false);
        }
    }

    return (
        <div className="animate-fade-up [animation-delay:60ms]">
            <button
                type="button"
                onClick={signIn}
                disabled={busy}
                className="flex min-h-12 w-full cursor-pointer items-center justify-center gap-3 rounded-2xl border border-line bg-white px-4 font-semibold text-ink shadow-sm transition hover:bg-surface disabled:cursor-not-allowed disabled:opacity-60"
            >
                <img src="/google.svg" alt="" className="-mx-2.5 size-11" />
                {busy ? "Opening Google…" : "Continue with Google"}
            </button>

            {showTerms && (
                <p className="mt-2 text-center text-xs text-slate-500">
                    By continuing with Google, you agree to the{" "}
                    <Link href="/terms" className="font-semibold text-brand hover:underline">Terms of Service</Link> and{" "}
                    <Link href="/privacy" className="font-semibold text-brand hover:underline">Privacy Policy</Link>.
                </p>
            )}

            {error && (
                <p role="alert" className="mt-3 rounded-2xl border border-red-200 bg-red-50 p-3 text-sm text-red-600">
                    {error}
                </p>
            )}

            <div className="my-5 flex items-center gap-3 text-xs text-slate-500" aria-hidden>
                <span className="h-px flex-1 bg-line" />
                or use your email
                <span className="h-px flex-1 bg-line" />
            </div>
        </div>
    );
}