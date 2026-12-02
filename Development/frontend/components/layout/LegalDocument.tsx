import { ChevronDown, type LucideIcon } from "lucide-react";

type Section = { heading: string; body: string; Icon?: LucideIcon };

type LegalDocumentProps = {
  title: string;
  intro?: string;
  updated?: string;
  sections?: Section[];
  tourTitle?: string;
  tourSections?: string;
  children?: React.ReactNode;
};

function toId(text: string) {
  return text.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
}

function SectionIcon({ Icon }: { Icon?: LucideIcon }) {
  if (!Icon) return null;
  return (
    <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-brand-soft text-brand">
      <Icon size={19} aria-hidden />
    </span>
  );
}

export default function LegalDocument({ title, intro, updated, sections = [], tourTitle, tourSections, children }: LegalDocumentProps) {
  return (
    <main className="mx-auto w-full max-w-5xl flex-1 px-4 pb-14 pt-8 sm:px-6 lg:pt-16">
      <header className="border-b border-line pb-6 lg:pb-10">
        <h1 data-tour={tourTitle} className="font-display text-3xl font-semibold text-brand-dark sm:text-4xl lg:text-5xl">
          {title}
        </h1>
        {intro && <p className="mt-3 max-w-2xl leading-relaxed text-ink/80 lg:text-lg">{intro}</p>}
        {updated && <p className="mt-3 text-sm text-mute">Last updated {updated}</p>}
      </header>

      {sections.length > 0 && (
        <div data-tour={tourSections}>
          <div className="mt-4 divide-y divide-line lg:hidden">
            {sections.map(({ heading, body, Icon }, index) => (
              <details key={heading} open={index === 0} className="group">
                <summary className="flex min-h-[60px] cursor-pointer list-none items-center gap-3 py-3 [&::-webkit-details-marker]:hidden">
                  <SectionIcon Icon={Icon} />
                  <h2 className="min-w-0 flex-1 font-semibold text-brand-dark">{heading}</h2>
                  <ChevronDown size={18} className="shrink-0 text-mute transition-transform duration-300 group-open:rotate-180" aria-hidden />
                </summary>
                <p className="pb-5 leading-relaxed text-ink/85">{body}</p>
              </details>
            ))}
          </div>

          <div className="mt-10 hidden grid-cols-[13rem_minmax(0,1fr)] gap-12 lg:grid">
            <nav aria-label="On this page">
              <div className="sticky top-24">
                <p className="text-sm font-semibold text-brand-dark">On this page</p>
                <ul className="mt-3 border-l border-line">
                  {sections.map(({ heading }) => (
                    <li key={heading}>
                      <a
                        href={`#${toId(heading)}`}
                        className="-ml-px block border-l-2 border-transparent py-1.5 pl-4 text-sm text-mute transition-colors hover:border-brand hover:text-brand-dark"
                      >
                        {heading}
                      </a>
                    </li>
                  ))}
                </ul>
              </div>
            </nav>
            <div className="max-w-3xl">
              {sections.map(({ heading, body, Icon }) => (
                <section key={heading} id={toId(heading)} className="flex scroll-mt-24 items-start gap-4 border-b border-line py-7 first:pt-0 last:border-0">
                  <SectionIcon Icon={Icon} />
                  <div className="min-w-0">
                    <h2 className="font-display text-xl font-semibold text-brand-dark">{heading}</h2>
                    <p className="mt-2 leading-relaxed text-ink/85">{body}</p>
                  </div>
                </section>
              ))}
            </div>
          </div>
        </div>
      )}

      {children}
    </main>
  );
}