"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { deleteUser, signOut } from "firebase/auth";
import { FirebaseError } from "firebase/app";
import { MailCheck } from "lucide-react";
import { auth } from "@/lib/firebase";
import { sendConfirmLink } from "@/lib/emailLinks";
import { useAuth } from "@/components/auth/AuthProvider";
import { Button } from "@/components/ui/Button";

export default function VerifyEmailPage() {
    const { user, loading } = useAuth();
    const router = useRouter();
    const [message, setMessage] = useState("");
    const [error, setError] = useState("");
    const [checking, setChecking] = useState(false);
    const [wait, setWait] = useState(0);
    const leaving = useRef(false);

    useEffect(() => {
        if (!loading && !user && !leaving.current) router.replace("/login");
    }, [loading, user, router]);

    useEffect(() => {
        const timer = setInterval(async () => {
            await auth.currentUser?.reload();
            if (auth.currentUser?.emailVerified) {
                clearInterval(timer);
                sessionStorage.setItem("cg-email-verified", "1");
                await signOut(auth);
                router.replace("/login");
            }
        }, 3000);
        return () => clearInterval(timer);
    }, [router]);

    useEffect(() => {
        if (wait <= 0) return;
        const timer = setTimeout(() => setWait(wait - 1), 1000);
        return () => clearTimeout(timer);
    }, [wait]);

    async function check() {
        setError("");
        setMessage("");
        setChecking(true);
        await auth.currentUser?.reload();
        if (auth.currentUser?.emailVerified) {
            sessionStorage.setItem("cg-email-verified", "1");
            await signOut(auth);
            router.replace("/login");
            return;
        }
        setError("Your email isn't confirmed yet. Open the link in the email we sent, then try again.");
        setChecking(false);
    }

    async function resend() {
        if (!auth.currentUser?.email) return;
        setError("");
        setMessage("");
        try {
            await sendConfirmLink(auth.currentUser.email);
            setMessage("We've sent a new link. Check your inbox and spam folder.");
            setWait(60);
        } catch (err) {
            setError(
                err instanceof FirebaseError && err.code === "auth/too-many-requests"
                    ? "Too many emails sent. Please wait a few minutes and try again."
                    : "We couldn't send the email. Please try again.",
            );
        }
    }

    async function switchEmail() {
        leaving.current = true;
        const current = auth.currentUser;
        if (current) await deleteUser(current).catch(() => signOut(auth));
        router.replace("/register");
    }

    return (
        <div className="w-full max-w-md animate-fade-up text-center">
            <span className="mx-auto grid size-14 place-items-center rounded-2xl bg-brand-soft text-brand animate-pop-in">
                <MailCheck size={28} />
            </span>
            <h1 className="mt-4 font-display text-2xl font-bold text-brand-dark">Confirm your email</h1>
            <p className="mt-2 text-sm text-slate-500">
                We sent a link to{" "}
                <span className="font-semibold text-ink [overflow-wrap:anywhere]">{user?.email}</span>. Open it to confirm your
                email. This page will move on by itself once it&apos;s done.
            </p>

            {message && (
                <p role="status" className="mt-4 rounded-2xl border border-ok/30 bg-ok-bg p-3 text-sm text-ok">
                    {message}
                </p>
            )}
            {error && (
                <p role="alert" className="mt-4 rounded-2xl border border-red-200 bg-red-50 p-3 text-sm text-red-600">
                    {error}
                </p>
            )}

            <Button size="lg" className="mt-6 w-full" onClick={check} disabled={checking}>
                {checking ? "Checking…" : "I've confirmed my email"}
            </Button>
            <Button variant="secondary" size="lg" className="mt-3 w-full" onClick={resend} disabled={wait > 0}>
                {wait > 0 ? `Resend email in ${wait}s` : "Resend email"}
            </Button>
            <button
                type="button"
                onClick={switchEmail}
                className="mt-3 inline-flex min-h-11 cursor-pointer items-center text-sm font-semibold text-brand hover:underline"
            >
                Use a different email
            </button>
        </div>
    );
}