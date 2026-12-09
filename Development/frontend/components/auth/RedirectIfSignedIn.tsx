"use client";

import { useEffect } from "react";
import { usePathname, useRouter } from "next/navigation";
import { useAuth } from "./AuthProvider";
import { needsVerification } from "./RequireAuth";

export default function RedirectIfSignedIn({ to = "/dashboard" }: { to?: string }) {
  const { user, loading } = useAuth();
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    if (loading || !user || pathname === "/reset-password") return;
    if (!needsVerification(user)) router.replace(to);
    else if (pathname !== "/verify-email") router.replace("/verify-email");
  }, [loading, user, router, to, pathname]);

  return null;
}