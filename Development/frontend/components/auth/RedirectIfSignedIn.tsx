"use client";

import { useEffect } from "react";
import { usePathname, useRouter } from "next/navigation";
import { useAuth } from "./AuthProvider";
import { SIGNING_UP_KEY } from "@/lib/signupFlags";

export default function RedirectIfSignedIn({ to = "/dashboard" }: { to?: string }) {
  const { user, loading } = useAuth();
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    if (loading || !user || pathname === "/reset-password") return;
    if (sessionStorage.getItem(SIGNING_UP_KEY)) return;
    router.replace(to);
  }, [loading, user, router, to, pathname]);

  return null;
}