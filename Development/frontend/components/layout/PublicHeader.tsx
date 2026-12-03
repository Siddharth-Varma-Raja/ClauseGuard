import Link from "next/link";
import Logo from "@/components/ui/Logo";
import { cookies } from "next/headers";

export default async function PublicHeader() {
  const signedIn = (await cookies()).get("cg_signed_in")?.value === "1";

  return (
    <header className="sticky top-0 z-40 border-b border-line bg-white/95 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-7xl items-center gap-4 px-4 sm:px-6">
        <Link href="/" >
          <Logo />
        </Link>

        <nav className="ml-auto flex items-center gap-2">
          <Link
            href={signedIn ? "/dashboard" : "/login"}
            className="inline-flex min-h-11 min-w-30 justify-center text-lg items-center rounded-lg px-4 py-2 font-semibold text-white bg-brand-dark hover:bg-brand"
          >
            {signedIn ? "Dashboard" : "Log in"}
          </Link>
        </nav>
      </div>
    </header>
  );
}