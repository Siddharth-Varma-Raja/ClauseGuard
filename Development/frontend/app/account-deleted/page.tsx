"use client";

import Link from "next/link";
import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { signOut } from "firebase/auth";
import { ArrowRight, CircleCheck } from "lucide-react";
import { auth } from "@/lib/firebase";
import Logo from "@/components/ui/Logo";

export default function AccountDeletedPage() {
    const router = useRouter();

    useEffect(() => {
        if (!sessionStorage.getItem("cg-account-removed")) {
            router.replace("/");
            return;
        }
        signOut(auth);
    }, [router]);

    return (
        <main className="flex min-h-screen flex-col items-center bg-[radial-gradient(130%_60%_at_50%_0%,#e3f1f2_0%,#f4faf9_50%,#ffffff_100%)] px-5 py-8">
            <Link href="/" className="w-fit">
                <Logo />
            </Link>

            <div className="flex w-full max-w-md flex-1 flex-col items-center justify-center text-center animate-fade-up">
                <span className="grid size-16 place-items-center rounded-3xl bg-ok-bg text-ok animate-pop-in">
                    <CircleCheck size={32} />
                </span>
                <h1 className="mt-5 font-display text-3xl font-semibold text-brand-dark">Your account has been deleted</h1>
                <p className="mt-3 text-slate-600">
                    You&apos;ve been signed out and can no longer use this account. Thanks for using ClauseGuard.
                </p>

                <Link
                    href="/"
                    onClick={() => sessionStorage.removeItem("cg-account-removed")}
                    className="group mt-8 inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-2xl bg-brand-dark px-6 font-semibold text-white transition-colors hover:bg-brand sm:w-auto"
                >
                    Back to home
                    <ArrowRight size={18} className="transition-transform group-hover:translate-x-1" />
                </Link>
            </div>
        </main>
    );
}