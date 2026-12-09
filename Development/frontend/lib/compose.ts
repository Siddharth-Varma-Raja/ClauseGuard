export type Mailer = "gmail" | "outlook" | "office" | "app";

export type Letter = { to: string; subject: string; body: string };

export const MAILERS: { value: Mailer; label: string }[] = [
  { value: "gmail", label: "Gmail" },
  { value: "outlook", label: "Outlook" },
  { value: "office", label: "Outlook" },
  { value: "app", label: "Email app" },
];

const BASE: Record<Mailer, string> = {
  gmail: "https://mail.google.com/mail/?view=cm&fs=1",
  outlook: "https://outlook.live.com/mail/0/deeplink/compose?",
  office: "https://outlook.office.com/mail/deeplink/compose?",
  app: "",
};

const LIMIT: Record<Mailer, number> = { gmail: 8000, outlook: 8000, office: 8000, app: 1800 };

const enc = encodeURIComponent;

function build(mailer: Mailer, { to, subject, body }: Letter) {
  if (mailer === "app") {
    const query = [`subject=${enc(subject)}`, body && `body=${enc(body)}`].filter(Boolean).join("&");
    return `mailto:${enc(to)}?${query}`;
  }
  const keys = mailer === "gmail" ? { subject: "su", lead: "&" } : { subject: "subject", lead: "" };
  const parts = [to && `to=${enc(to)}`, `${keys.subject}=${enc(subject)}`, body && `body=${enc(body)}`].filter(Boolean);
  return BASE[mailer] + keys.lead + parts.join("&");
}

export function composeUrl(mailer: Mailer, letter: Letter) {
  const full = build(mailer, letter);
  if (full.length <= LIMIT[mailer]) return { url: full, trimmed: false };
  return { url: build(mailer, { ...letter, body: "" }), trimmed: true };
}

export function looksLikeEmail(value: string) {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value);
}
