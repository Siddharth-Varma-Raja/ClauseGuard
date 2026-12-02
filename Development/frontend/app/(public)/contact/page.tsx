import type { Metadata } from "next";
import { Bug, FileWarning, Lightbulb, Mail } from "lucide-react";
import LegalDocument from "@/components/layout/LegalDocument";

export const metadata: Metadata = { title: "Contact" };

const REASONS = [
  { heading: "Found a bug", Icon: Bug, body: "Tell us what you were doing and what went wrong. A screenshot helps." },
  { heading: "Think we got a clause wrong", Icon: FileWarning, body: "Tell us which clause it was and what you expected ClauseGuard to say." },
  { heading: "Have an idea", Icon: Lightbulb, body: "Anything that would make ClauseGuard more useful for renters." },
];

const HELP = [
  { name: "Threshold", href: "https://threshold.ie" },
  { name: "Citizens Information", href: "https://www.citizensinformation.ie" },
  { name: "Residential Tenancies Board", href: "https://www.rtb.ie" },
];

export default function Contact() {
  return (
    <LegalDocument
      title="Contact us"
      intro="We’d really like to hear from you, whether you’ve found a bug, think we got a clause wrong, or have an idea that would make ClauseGuard more useful."
    >
      <ul className="mt-6 grid gap-3 lg:mt-10 lg:grid-cols-3 lg:gap-5">
        {REASONS.map(({ heading, body, Icon }) => (
          <li key={heading} className="flex items-start gap-3 rounded-2xl border border-line bg-white p-4 lg:flex-col lg:gap-4 lg:rounded-3xl lg:p-6">
            <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-brand-soft text-brand">
              <Icon size={19} aria-hidden />
            </span>
            <div>
              <h2 className="font-semibold text-brand-dark lg:font-display lg:text-lg">{heading}</h2>
              <p className="mt-1 text-sm leading-relaxed text-ink/80">{body}</p>
            </div>
          </li>
        ))}
      </ul>

      <div className="mt-4 grid gap-4 lg:mt-5 lg:grid-cols-2 lg:items-start lg:gap-5">
        <div className="flex items-start gap-4 rounded-3xl bg-brand-dark p-6 text-white">
          <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-white/10">
            <Mail size={19} aria-hidden />
          </span>
          <div>
            <h2 className="font-display text-xl font-semibold">Email us</h2>
            <p className="mt-1 text-white/80">Our email address will be added here soon.</p>
          </div>
        </div>

        <div className="rounded-3xl border border-line p-6">
          <h2 className="font-display text-xl font-semibold text-brand-dark">Need help with a tenancy problem?</h2>
          <p className="mt-2 leading-relaxed text-ink/85">ClauseGuard can’t give legal advice. These organisations offer free help to renters in Ireland.</p>
          <ul className="mt-4 flex flex-wrap gap-2">
            {HELP.map((item) => (
              <li key={item.name}>
                <a
                  href={item.href}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex min-h-11 items-center rounded-full border border-line px-4 text-sm font-semibold text-brand-dark transition-colors hover:border-brand hover:bg-brand-soft"
                >
                  {item.name}
                </a>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </LegalDocument>
  );
}