"use client";

import { useEffect, useRef, useState } from "react";
import Image from "next/image";
import {
  Check,
  ChevronDown,
  Copy,
  FileText,
  MessageCircleQuestion,
  MessagesSquare,
  PenLine,
  PiggyBank,
  RotateCcw,
  Scale,
  Send,
  ShieldAlert,
  ShieldCheck,
  Signature,
  X,
} from "lucide-react";
import { ApiError, askAboutClause, askAboutLease, errorMessage } from "@/lib/api";
import type { ChatMessage, Clause } from "@/lib/notice-types";
import { STATUS } from "@/lib/status";
import { cn } from "@/lib/cn";
import { useAuth } from "@/components/auth/AuthProvider";

type Message = ChatMessage & { clause?: Pick<Clause, "id" | "number" | "title"> };

const CLAUSE_SUGGESTIONS = [
  { text: "Is this clause legal in Ireland?", Icon: Scale },
  { text: "What should I ask my landlord to change?", Icon: PenLine },
  { text: "What happens if I sign it as it is?", Icon: Signature },
];
const GENERAL_SUGGESTIONS = [
  { text: "Which clauses should I worry about most?", Icon: ShieldAlert },
  { text: "Is my deposit within the legal limit?", Icon: PiggyBank },
  { text: "What should I ask my landlord before signing?", Icon: MessagesSquare },
];
const MAX_QUESTION_LENGTH = 1000;

function inline(text: string) {
  return text.split(/(\*\*[^*]+\*\*)/g).map((part, i) =>
    part.length > 4 && part.startsWith("**") && part.endsWith("**") ? (
      <strong key={i} className="font-semibold text-brand-dark">
        {part.slice(2, -2)}
      </strong>
    ) : (
      part
    ),
  );
}

function Answer({ text }: { text: string }) {
  const blocks: React.ReactNode[] = [];
  let list: { ordered: boolean; items: string[] } | null = null;

  const flush = () => {
    if (!list) return;
    const { ordered, items } = list;
    const children = items.map((item, i) => <li key={i}>{inline(item)}</li>);
    blocks.push(
      ordered ? (
        <ol key={blocks.length} className="list-decimal space-y-1 pl-5 marker:text-mute">{children}</ol>
      ) : (
        <ul key={blocks.length} className="list-disc space-y-1 pl-5 marker:text-brand">{children}</ul>
      ),
    );
    list = null;
  };

  for (const raw of text.split("\n")) {
    const line = raw.trim();
    const bullet = line.match(/^[*-]\s+(.*)/);
    const numbered = line.match(/^\d+[.)]\s+(.*)/);
    const item = bullet ?? numbered;
    if (item) {
      const ordered = !bullet;
      if (!list || list.ordered !== ordered) {
        flush();
        list = { ordered, items: [] };
      }
      list.items.push(item[1]);
    } else {
      flush();
      if (line) blocks.push(<p key={blocks.length}>{inline(line.replace(/^#+\s*/, ""))}</p>);
    }
  }
  flush();
  return <>{blocks}</>;
}

function BotAvatar({ big = false }: { big?: boolean }) {
  return (
    <span
      className={cn(
        "grid shrink-0 place-items-center rounded-full bg-gradient-to-br from-brand to-brand-dark shadow-sm",
        big ? "size-16" : "size-8",
      )}
      aria-hidden
    >
      <Image src="/logo-light.svg" alt="" width={big ? 34 : 18} height={big ? 19 : 10} loading="eager" />
    </span>
  );
}

export default function AskClauseGuard({
  analysisId,
  open,
  reference,
  onOpenChange,
  onClearReference,
  hideButtonOnMobile = false,
  hideButtonOnDesktop = false,
  mobileButtonClass = "max-md:bottom-[calc(5rem+env(safe-area-inset-bottom))]",
}: {
  analysisId: string;
  open: boolean;
  reference: Clause | null;
  onOpenChange: (open: boolean) => void;
  onClearReference: () => void;
  hideButtonOnMobile?: boolean;
  hideButtonOnDesktop?: boolean;
  mobileButtonClass?: string;
}) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [question, setQuestion] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const [limitReached, setLimitReached] = useState("");
  const [copied, setCopied] = useState(-1);
  const bottomRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const { user } = useAuth();
  const firstName = user?.displayName?.trim().split(" ")[0];
  const closeRef = useRef<HTMLButtonElement>(null);
  const [screen, setScreen] = useState<{ height: number; top: number } | null>(null);
  const openRef = useRef(open);

  useEffect(() => {
    openRef.current = open;
  });

  useEffect(() => {
    if (!open) return;
    if (window.matchMedia("(max-width: 639px)").matches) closeRef.current?.focus({ preventScroll: true });
    else inputRef.current?.focus();
  }, [open, reference?.id]);

  useEffect(() => {
    const view = window.visualViewport;
    if (!open || !view || !window.matchMedia("(max-width: 639px)").matches) return;
    const update = () => setScreen({ height: view.height, top: view.offsetTop });
    const frame = requestAnimationFrame(update);
    view.addEventListener("resize", update);
    view.addEventListener("scroll", update);
    document.documentElement.style.overflow = "hidden";
    if (!history.state?.askOpen) history.pushState({ ...history.state, askOpen: true }, "");
    const onBack = () => onOpenChange(false);
    window.addEventListener("popstate", onBack);
    return () => {
      cancelAnimationFrame(frame);
      view.removeEventListener("resize", update);
      view.removeEventListener("scroll", update);
      window.removeEventListener("popstate", onBack);
      document.documentElement.style.overflow = "";
      setScreen(null);
      setTimeout(() => {
        if (!openRef.current && history.state?.askOpen) history.back();
      });
    };
  }, [open, onOpenChange]);

  useEffect(() => {
    if (messages.length > 0) bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, sending]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onOpenChange(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onOpenChange]);

  async function ask(text: string) {
    const trimmed = text.trim();
    if (!trimmed || sending || limitReached) return;

    const history = messages;
    const about = reference ? { id: reference.id, number: reference.number, title: reference.title } : undefined;
    setMessages([...history, { role: "user", text: trimmed, clause: about }]);
    setQuestion("");
    setError("");
    setSending(true);

    const plainHistory: ChatMessage[] = history.map(({ role, text: t }) => ({ role, text: t }));
    try {
      const answer = about
        ? await askAboutClause(analysisId, about.id, trimmed, plainHistory)
        : await askAboutLease(analysisId, trimmed, plainHistory);
      setMessages((prev) => [...prev, { role: "assistant", text: answer }]);
    } catch (err) {
      setMessages(history);
      setQuestion(trimmed);
      if (err instanceof ApiError && err.status === 429) {
        setLimitReached(errorMessage(err, "You've reached today's question limit. You can ask again tomorrow."));
      } else {
        setError(errorMessage(err, "We couldn't get an answer. Please try again."));
      }
    } finally {
      setSending(false);
    }
  }

  async function copy(text: string, index: number) {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(index);
      setTimeout(() => setCopied(-1), 1500);
    } catch {
      setCopied(-1);
    }
  }

  function newChat() {
    setMessages([]);
    setError("");
    inputRef.current?.focus();
  }

  const suggestions = reference ? CLAUSE_SUGGESTIONS : GENERAL_SUGGESTIONS;

  return (
    <>
      <section
        role="dialog"
        aria-label="Ask ClauseGuard"
        aria-hidden={!open}
        inert={!open}
        style={screen ?? undefined}
        className={cn(
          "fixed inset-x-0 top-0 z-[70] flex h-dvh flex-col overflow-hidden bg-white shadow-2xl ring-1 ring-brand-dark/10 transition-all duration-300 ease-out motion-reduce:transition-none sm:inset-x-auto sm:top-auto sm:bottom-24 sm:right-6 sm:h-[min(600px,calc(100vh-8rem))] sm:w-[420px] sm:origin-bottom-right sm:rounded-3xl",
          open
            ? "translate-y-0 opacity-100 sm:scale-100"
            : "pointer-events-none max-sm:translate-y-full sm:translate-y-4 sm:scale-95 sm:opacity-0",
        )}
      >
        <header className="relative overflow-hidden bg-gradient-to-br from-brand-dark via-brand-dark to-brand px-5 pb-4 pt-[max(1rem,env(safe-area-inset-top))] text-white sm:pt-4">
          <span className="pointer-events-none absolute -right-10 -top-16 size-44 rounded-full bg-white/[0.06]" aria-hidden />
          <span className="pointer-events-none absolute -right-2 top-10 size-20 rounded-full bg-white/[0.05]" aria-hidden />
          <div className="relative flex items-center justify-between gap-3">
            <div className="flex min-w-0 items-center gap-3">
              <span className="grid size-10 shrink-0 place-items-center rounded-full bg-white/10 ring-1 ring-white/20">
                <Image src="/logo-light.svg" alt="" width={22} height={12} loading="eager" />
              </span>
              <div className="min-w-0">
                <h2 className="font-display text-lg font-semibold leading-tight">Ask ClauseGuard</h2>
                <p className="truncate text-xs text-white/75">Answers from your lease, in plain English</p>
              </div>
            </div>
            <div className="flex shrink-0 items-center gap-1">
              {messages.length > 0 && (
                <button
                  type="button"
                  onClick={newChat}
                  aria-label="Start a new chat"
                  title="New chat"
                  className="grid size-9 cursor-pointer place-items-center rounded-full text-white/80 transition-colors hover:bg-white/15 hover:text-white max-sm:size-11"
                >
                  <RotateCcw size={17} />
                </button>
              )}
              <button
                ref={closeRef}
                type="button"
                onClick={() => onOpenChange(false)}
                aria-label="Collapse chat"
                title="Collapse"
                className="grid size-9 cursor-pointer place-items-center rounded-full text-white/80 transition-colors hover:bg-white/15 hover:text-white max-sm:size-11"
              >
                <ChevronDown size={20} />
              </button>
            </div>
          </div>
        </header>

        <div className="flex-1 space-y-5 overflow-auto bg-gradient-to-b from-brand-soft/50 to-white to-40% p-4">
          {messages.length === 0 && (
            <div className="flex flex-col items-center pt-4 text-center">
              <div className="stagger flex flex-col items-center">
                <BotAvatar big />
                <h3 className="mt-4 font-display text-2xl font-semibold text-brand-dark">Hi {firstName || "there"}!</h3>
                <p className="mt-1 max-w-[32ch] text-sm text-mute">
                  {reference
                    ? `What would you like to know about clause ${reference.number}? Ask me anything, or start with one of these.`
                    : "What would you like to know about your lease? Ask me anything, or start with one of these."}
                </p>
              </div>
              <ul className="stagger mt-5 w-full space-y-2 text-left [--delay:250ms]">
                {suggestions.map(({ text, Icon }) => (
                  <li key={text}>
                    <button
                      type="button"
                      onClick={() => ask(text)}
                      disabled={!!limitReached}
                      className="group flex min-h-11 w-full cursor-pointer items-center gap-3 rounded-2xl border border-line bg-white p-2.5 text-left text-sm font-medium text-brand-dark shadow-sm transition-all hover:-translate-y-0.5 hover:border-brand/40 hover:shadow-md disabled:cursor-not-allowed disabled:opacity-50 disabled:hover:translate-y-0 disabled:hover:shadow-sm"
                    >
                      <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-brand-soft text-brand transition-colors group-hover:bg-brand group-hover:text-white">
                        <Icon size={17} aria-hidden />
                      </span>
                      {text}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {messages.length > 0 && (
            <div className="flex items-start gap-2.5">
              <BotAvatar />
              <p className="max-w-[85%] rounded-2xl rounded-tl-md border border-line bg-white px-4 py-3 text-sm leading-relaxed text-ink shadow-sm">
                Hi {firstName || "there"}! I&apos;m ClauseGuard, your lease assistant. Ask me anything about your lease or any of its clauses.
              </p>
            </div>
          )}

          {messages.map((m, i) =>
            m.role === "user" ? (
              <div key={i} className="flex animate-fade-up flex-col items-end">
                {m.clause && (
                  <span className="mb-1.5 inline-flex max-w-[85%] items-center gap-1 truncate rounded-full bg-brand-soft px-2.5 py-0.5 text-[11px] font-semibold text-brand-dark">
                    <FileText size={11} aria-hidden />
                    Clause {m.clause.number} · {m.clause.title}
                  </span>
                )}
                <p className="max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-br-md bg-gradient-to-br from-brand to-brand-dark px-4 py-2.5 text-sm leading-relaxed text-white shadow-sm">
                  {m.text}
                </p>
              </div>
            ) : (
              <div key={i} className="flex animate-fade-up items-start gap-2.5">
                <BotAvatar />
                <div className="min-w-0 max-w-[85%]">
                  <div className="space-y-2 rounded-2xl rounded-tl-md border border-line bg-white px-4 py-3 text-sm leading-relaxed text-ink shadow-sm">
                    <Answer text={m.text} />
                  </div>
                  <button
                    type="button"
                    onClick={() => copy(m.text, i)}
                    className="mt-1 inline-flex cursor-pointer items-center gap-1 rounded-full px-2 py-1 text-xs text-mute transition-colors hover:bg-surface hover:text-ink max-sm:min-h-11"
                  >
                    {copied === i ? <Check size={13} className="animate-pop-in text-brand" aria-hidden /> : <Copy size={13} aria-hidden />}
                    {copied === i ? "Copied" : "Copy"}
                  </button>
                </div>
              </div>
            ),
          )}

          {sending && (
            <div className="flex animate-fade-in items-start gap-2.5">
              <BotAvatar />
              <p role="status" className="flex items-center gap-1 rounded-2xl rounded-tl-md border border-line bg-white px-4 py-3.5 shadow-sm">
                <span className="sr-only">Thinking…</span>
                <span className="typing-dot size-2 rounded-full bg-brand" aria-hidden />
                <span className="typing-dot size-2 rounded-full bg-brand" aria-hidden />
                <span className="typing-dot size-2 rounded-full bg-brand" aria-hidden />
              </p>
            </div>
          )}
          <div ref={bottomRef} />
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            ask(question);
          }}
          className="border-t border-line bg-white p-3 pb-[max(0.75rem,env(safe-area-inset-bottom))]"
        >
          {limitReached && (
            <p role="alert" className="mb-2 animate-fade-in rounded-xl border border-warn-line bg-warn-bg p-2.5 text-sm text-ink">
              {limitReached}
            </p>
          )}
          {error && (
            <p role="alert" className="mb-2 animate-fade-in rounded-xl border border-bad-line bg-bad-bg p-2.5 text-sm text-bad">
              {error}
            </p>
          )}

          <div className="rounded-3xl border border-line bg-surface transition-all focus-within:border-brand focus-within:bg-white focus-within:shadow-[0_0_0_4px_rgb(14_85_96/0.12)]">
            {reference && (
              <div className="px-2.5 pt-2.5">
                <span
                  key={reference.id}
                  className="inline-flex max-w-full animate-pop-in items-center gap-1.5 rounded-xl border border-line bg-white py-1 pl-2 pr-1 text-xs shadow-sm"
                >
                  <span className={cn("size-2 shrink-0 rounded-full", STATUS[reference.status].solid)} aria-hidden />
                  <FileText size={13} className="shrink-0 text-brand" aria-hidden />
                  <span className="truncate font-semibold text-ink">
                    Clause {reference.number} · {reference.title}
                  </span>
                  <span className="shrink-0 text-mute">p. {reference.page}</span>
                  <button
                    type="button"
                    onClick={onClearReference}
                    aria-label={`Remove clause ${reference.number} and ask in general`}
                    title="Remove (ask in general)"
                    className="grid size-5 shrink-0 cursor-pointer place-items-center rounded-full text-mute transition-colors hover:bg-line hover:text-ink max-sm:-my-3 max-sm:size-11"
                  >
                    <X size={12} />
                  </button>
                </span>
              </div>
            )}
            <div className="flex items-end gap-2 p-1.5 pl-4">
              <label htmlFor="ask-clauseguard-question" className="sr-only">
                Your question
              </label>
              <textarea
                id="ask-clauseguard-question"
                ref={inputRef}
                rows={1}
                value={question}
                disabled={!!limitReached}
                maxLength={MAX_QUESTION_LENGTH}
                onChange={(e) => setQuestion(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    ask(question);
                  }
                }}
                placeholder={limitReached ? "Daily limit reached" : reference ? `Ask about clause ${reference.number}…` : "Ask about your lease…"}
                className="field-sizing-content max-h-32 min-h-10 flex-1 resize-none bg-transparent py-2.5 text-sm"
                style={{ outline: "none" }}
              />
              <button
                type="submit"
                disabled={sending || !question.trim() || !!limitReached}
                aria-label="Send question"
                className="grid size-10 shrink-0 cursor-pointer place-items-center rounded-full bg-gradient-to-br from-brand to-brand-dark text-white shadow-md transition-all hover:scale-105 disabled:cursor-not-allowed disabled:from-line disabled:to-line disabled:text-mute disabled:shadow-none disabled:hover:scale-100 max-sm:size-11"
              >
                <Send size={17} className="-translate-x-px translate-y-px" />
              </button>
            </div>
          </div>
          <p className="mt-2 flex items-center justify-center gap-1.5 text-[11px] text-mute">
            <ShieldCheck size={12} aria-hidden />
            AI answers are general information, not legal advice.
            {question.length > MAX_QUESTION_LENGTH - 200 && (
              <span className="font-semibold text-ink">
                {question.length}/{MAX_QUESTION_LENGTH}
              </span>
            )}
          </p>
        </form>
      </section>

      <button
        type="button"
        onClick={() => onOpenChange(!open)}
        aria-expanded={open}
        aria-label={open ? "Collapse Ask ClauseGuard" : "Open Ask ClauseGuard"}
        data-tour="ask-clauseguard"
        className={cn(
          "fixed bottom-6 right-6 z-50 grid size-14 max-md:right-4 cursor-pointer place-items-center rounded-full bg-gradient-to-br from-brand to-brand-dark text-white shadow-xl ring-4 ring-white transition-all duration-300 hover:scale-105",
          mobileButtonClass,
          hideButtonOnMobile && "max-md:hidden",
          hideButtonOnDesktop && "lg:hidden",
        )}
      >
        <span key={open ? "open" : "closed"} className="animate-pop-in">
          {open ? <ChevronDown size={24} /> : <MessageCircleQuestion size={24} />}
        </span>
        {!open && reference && (
          <span className="absolute right-1 top-1 size-3.5 rounded-full border-2 border-white bg-warn-solid" aria-hidden />
        )}
      </button>
    </>
  );
}