'use client'

import Link from "next/link"

const linkHoverClass = "inline-flex min-h-11 items-center px-2 text-md hover:text-brand transition-colors duration-300 ease-in-out"

export default function Footer() {
  return (
    <footer className="border-t border-line bg-white p-3">
      <div className="flex flex-col sm:flex-row justify-between items-center gap-4 container mx-auto px-6 py-6 text-mute">
        <p className="text-md">© 2026 ClauseGuard</p>
        <nav className="flex flex-row flex-wrap justify-center gap-x-2 sm:gap-x-3">
          <Link href="/terms" className={linkHoverClass}>Terms</Link>
          <Link href="/privacy" className={linkHoverClass}>Privacy</Link>
          <Link href="/contact" className={linkHoverClass}>Contact</Link>
          <Link href="/about" className={linkHoverClass}>About</Link>
        </nav>
      </div>
    </footer>
  )
}