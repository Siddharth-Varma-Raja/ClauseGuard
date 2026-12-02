import type { LucideIcon } from "lucide-react";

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
          <div className="mt-8 lg:mt-10 lg:grid lg:grid-cols-[13rem_minmax(0,1fr)] lg:gap-12">
            <nav aria-label="On this page" className="mb-8 border-b border-line pb-8 lg:mb-0 lg:border-0 lg:pb-0">
              <div className="lg:sticky lg:top-24">
                <p className="font-display text-lg font-semibold text-brand-dark lg:font-sans lg:text-sm">On this page</p>
                <ul className="mt-3 border-l border-line">
                  {sections.map(({ heading }, index) => (
                    <li key={heading}>
                      <a
                        href={`#${toId(heading)}`}
                        className="-ml-px flex min-h-11 items-center border-l-2 border-transparent py-1.5 pl-4 font-medium text-brand transition-colors hover:border-brand hover:text-brand-dark lg:min-h-0 lg:font-normal lg:text-sm lg:text-mute"
                      >
                        {index + 1}. {heading}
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