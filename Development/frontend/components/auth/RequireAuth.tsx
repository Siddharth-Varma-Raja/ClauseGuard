"use client";

import { useEffect } from "react";
import { usePathname, useRouter } from "next/navigation";
import type { User } from "firebase/auth";
import LoadingState from "@/components/ui/LoadingState";
import { useAuth } from "./AuthProvider";

export function needsVerification(user: User) {
  const created = Date.parse(user.metadata?.creationTime ?? "");
  return !user.emailVerified && created > Date.parse("2026-12-09T00:00:00Z");
}

export default function RequireAuth({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth();
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    if (!loading && !user) {
      router.replace(`/login?next=${encodeURIComponent(pathname)}`);
    } else if (user && needsVerification(user)) {
      router.replace("/verify-email");
    }
  }, [loading, user, router, pathname]);

  if (loading || !user || needsVerification(user)) {
    return <LoadingState label="Checking your account…" />;
  }

  return children;
}