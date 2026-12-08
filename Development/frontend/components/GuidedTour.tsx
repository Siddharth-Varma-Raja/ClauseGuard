"use client";

import { useEffect, useRef, useState } from "react";
import { X } from "lucide-react";
import type { TourStep } from "@/lib/tours";
import { cn } from "@/lib/cn";

const storageKey = (tourId: string) => `clauseguard-tour-${tourId}`;

export function hasSeenTour(tourId: string) {
  try {
    return localStorage.getItem(storageKey(tourId)) === "yes";
  } catch {
    return false;
  }
}

const ONBOARDING_KEY = "clauseguard-onboarding";

export function startOnboarding(uid: string) {
  try {
    sessionStorage.setItem(ONBOARDING_KEY, uid);
  } catch { }
}

export function endOnboarding() {
  try {
    sessionStorage.removeItem(ONBOARDING_KEY);
  } catch { }
}

export function isOnboarding(uid: string | undefined) {
  if (!uid) return false;
  try {
    return sessionStorage.getItem(ONBOARDING_KEY) === uid;
  } catch {
    return false;
  }
}

function markTourSeen(tourId: string) {
  try {
    localStorage.setItem(storageKey(tourId), "yes");
  } catch { }
}

function findTarget(target: string) {
  return Array.from(document.querySelectorAll(`[data-tour="${target}"]`)).find((el) => el.getClientRects().length > 0);
}

function pinnedTop(target: Element) {
  let bottom = 0;
  document.querySelectorAll("header, .sticky, .fixed").forEach((el) => {
    if (!el.getClientRects().length || el.contains(target) || target.contains(el)) return;
    const style = getComputedStyle(el);
    const top = parseFloat(style.top);
    const height = el.getBoundingClientRect().height;
    if (Number.isNaN(top) || top > 80 || height > 200) return;
    const sticky = style.position === "sticky" && el.parentElement?.contains(target) && el.compareDocumentPosition(target) & Node.DOCUMENT_POSITION_FOLLOWING;
    if (style.position === "fixed" || sticky) bottom = Math.max(bottom, top + height);
  });
  return bottom;
}

export default function GuidedTour({ tourId, steps: allSteps, onClose }: { tourId: string; steps: TourStep[]; onClose: () => void }) {
  const [steps] = useState(() => {
    const shown = allSteps.filter((s) => findTarget(s.target));
    return shown.length ? shown : allSteps;
  });
  const [index, setIndex] = useState(0);
  const cardRef = useRef<HTMLDivElement>(null);
  const nextButtonRef = useRef<HTMLButtonElement>(null);
  const [mobile] = useState(() => window.matchMedia("(max-width: 639px)").matches);
  const [cardLeft, setCardLeft] = useState(false);
  const [closing, setClosing] = useState(false);

  const step = steps[index];
  const isLast = index === steps.length - 1;

  function finish() {
    if (closing) return;
    markTourSeen(tourId);
    document.querySelector(".tour-on")?.classList.remove("tour-on");
    if (!window.matchMedia("(prefers-reduced-motion: no-preference)").matches) return onClose();
    setClosing(true);
    setTimeout(onClose, 250);
  }

  useEffect(() => {
    const startY = window.scrollY;
    document.body.style.paddingBottom = "50vh";
    return () => {
      document.body.style.paddingBottom = "";
      const smooth = window.matchMedia("(prefers-reduced-motion: no-preference)").matches;
      window.scrollTo({ top: startY, behavior: smooth ? "smooth" : "auto" });
    };
  }, []);

  useEffect(() => {
    if (!step) return;
    nextButtonRef.current?.focus({ preventScroll: true });
    const element = findTarget(step.target);
    if (!element) return;

    const target = element as HTMLElement;
    target.classList.add("tour-focus");
    const glow = requestAnimationFrame(() => requestAnimationFrame(() => target.classList.add("tour-on")));
    const fixed = getComputedStyle(target).position === "fixed";
    const frame = requestAnimationFrame(() => setCardLeft(fixed));
    const cover = pinnedTop(target);
    const card = (cardRef.current?.offsetHeight ?? 220) + 32;
    const space = window.innerHeight - cover - card - 16;
    const height = target.getBoundingClientRect().height;
    const centre = height < space ? (space - height) / 2 : 0;
    const smooth = window.matchMedia("(prefers-reduced-motion: no-preference)").matches;
    target.style.scrollMarginTop = `${cover + 16 + centre}px`;
    if (!fixed) target.scrollIntoView({ block: "start", behavior: smooth ? "smooth" : "auto" });

    return () => {
      cancelAnimationFrame(frame);
      cancelAnimationFrame(glow);
      target.classList.remove("tour-focus", "tour-on");
      target.style.scrollMarginTop = "";
    };
  }, [step]);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") finish();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  if (!step) return null;

  return (
    <div
      ref={cardRef}
      role="dialog"
      aria-label="Guided tour"
      className={cn(
        "fixed z-[100] bg-white p-5 text-ink shadow-2xl ring-1 ring-line",
        mobile
          ? "inset-x-0 bottom-0 rounded-t-3xl pb-[max(1.25rem,env(safe-area-inset-bottom))] animate-sheet-up"
          : cn("bottom-6 w-[360px] rounded-3xl animate-pop-in", cardLeft ? "left-6" : "right-6"),
        closing && (mobile ? "[animation:sheetDown_0.25s_ease-in_forwards]!" : "[animation:tourOut_0.2s_ease-in_forwards]!"),
      )}
    >
      {mobile && <span aria-hidden className="mx-auto -mt-2 mb-3 block h-1 w-10 rounded-full bg-line" />}
      <div className="flex items-start justify-between gap-3">
        <p className="text-sm font-semibold text-brand">
          Step {index + 1} of {steps.length}
        </p>
        <button
          onClick={finish}
          aria-label="Close the tour"
          className="-mr-2 -mt-2 grid size-11 cursor-pointer place-items-center rounded-full text-mute hover:bg-surface"
        >
          <X size={18} />
        </button>
      </div>

      <div key={index} className="animate-fade-in">
        <h2 className="mt-1 font-display text-xl font-semibold text-brand-dark">{step.title}</h2>
        <p aria-live="polite" className="mt-2 leading-relaxed text-mute">
          {step.text}
        </p>
      </div>

      <div className="mt-5 flex items-center justify-between gap-3">
        <div className="flex gap-1.5" aria-hidden>
          {steps.map((s, i) => (
            <span key={s.target} className={cn("h-1.5 rounded-full transition-all", i === index ? "w-5 bg-brand" : "w-1.5 bg-line")} />
          ))}
        </div>

        <div className="flex items-center gap-2">
          {index === 0 ? (
            <button onClick={finish} className="min-h-11 cursor-pointer px-2 text-sm font-semibold text-mute hover:text-ink">
              Skip tour
            </button>
          ) : (
            <button
              onClick={() => setIndex(index - 1)}
              className="min-h-11 cursor-pointer rounded-full px-3 text-sm font-semibold text-brand-dark hover:bg-surface"
            >
              Back
            </button>
          )}
          <button
            ref={nextButtonRef}
            onClick={() => (isLast ? finish() : setIndex(index + 1))}
            className="min-h-11 cursor-pointer rounded-full bg-brand px-5 text-sm font-semibold text-white hover:bg-brand-dark"
          >
            {isLast ? "Got it" : "Next"}
          </button>
        </div>
      </div>
    </div>
  );
}