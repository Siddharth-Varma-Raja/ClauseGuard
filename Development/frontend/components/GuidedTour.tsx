"use client";

import { useEffect, useRef, useState } from "react";
import { X } from "lucide-react";
import type { TourStep } from "@/lib/tours";
import { cn } from "@/lib/cn";

type Box = { top: number; left: number; width: number; height: number };

const PADDING = 8;
const GAP = 14;
const MASK_COLOUR = "rgb(8 28 33 / 0.62)";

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
  } catch {

  }
}

export function endOnboarding() {
  try {
    sessionStorage.removeItem(ONBOARDING_KEY);
  } catch {

  }
}

export function isOnboarding(uid: string | undefined) {
  if (!uid) return false;
  try {
    return sessionStorage.getItem(ONBOARDING_KEY) === uid;
  } catch {
    return false;
  }
}

function topCover(target: Element) {
  let bottom = 0;
  document.querySelectorAll("header, .sticky").forEach((el) => {
    const style = getComputedStyle(el);
    const top = parseFloat(style.top);
    if (el.contains(target) || target.contains(el) || !el.getClientRects().length) return;
    if (style.position !== "sticky" || Number.isNaN(top) || top > 80) return;
    bottom = Math.max(bottom, top + el.getBoundingClientRect().height);
  });
  return bottom;
}

function markTourSeen(tourId: string) {
  try {
    localStorage.setItem(storageKey(tourId), "yes");
  } catch {

  }
}

export default function GuidedTour({
  tourId,
  steps: allSteps,
  onClose,
}: {
  tourId: string;
  steps: TourStep[];
  onClose: () => void;
}) {
  const [steps] = useState(() => {
    const shown = allSteps.filter((s) => Array.from(document.querySelectorAll(`[data-tour="${s.target}"]`)).some((el) => el.getClientRects().length > 0));
    return shown.length ? shown : allSteps;
  });
  const [index, setIndex] = useState(0);
  const [box, setBox] = useState<Box | null>(null);
  const nextButtonRef = useRef<HTMLButtonElement>(null);
  const cardRef = useRef<HTMLDivElement>(null);
  const [mobile] = useState(() => window.matchMedia("(max-width: 639px)").matches);

  const step = steps[index];
  const isLast = index === steps.length - 1;

  function finish() {
    markTourSeen(tourId);
    onClose();
  }

  useEffect(() => {
    if (!step) return;
    nextButtonRef.current?.focus();
    const element = Array.from(document.querySelectorAll(`[data-tour="${step.target}"]`)).find((el) => el.getClientRects().length > 0);

    if (!element) {
      const frame = requestAnimationFrame(() => setBox(null));
      return () => cancelAnimationFrame(frame);
    }

    const tall = element.getBoundingClientRect().height > window.innerHeight * 0.4;
    if (mobile) window.scrollTo({ top: element.getBoundingClientRect().top + window.scrollY - topCover(element) - 16, behavior: "smooth" });
    else if (tall) window.scrollTo({ top: element.getBoundingClientRect().top + window.scrollY - 80, behavior: "smooth" });
    else element.scrollIntoView({ behavior: "smooth", block: "center" });

    function measure() {
      const rect = element!.getBoundingClientRect();
      const top = Math.max(rect.top, mobile ? topCover(element!) + PADDING : PADDING * 2);
      const left = Math.max(rect.left, PADDING * 2);
      const right = Math.min(rect.right, window.innerWidth - PADDING * 2);
      let height = rect.bottom - top;
      if (tall) height = Math.min(height, window.innerHeight * 0.45);
      if (mobile) {
        const space = window.innerHeight - (cardRef.current?.offsetHeight ?? 260) - PADDING * 2 - top;
        height = Math.max(32, Math.min(height, space));
      }
      setBox({ top, left, width: right - left, height });
    }

    const frame = requestAnimationFrame(measure);
    window.addEventListener("scroll", measure, true);
    window.addEventListener("resize", measure);

    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("scroll", measure, true);
      window.removeEventListener("resize", measure);
    };
  }, [step, mobile]);

  useEffect(() => {
    if (!mobile) return;
    document.body.style.paddingBottom = "60vh";
    return () => {
      document.body.style.paddingBottom = "";
    };
  }, [mobile]);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") finish();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  if (!step) return null;

  const cardWidth = Math.min(360, window.innerWidth - 32);
  let cardStyle: React.CSSProperties = { left: "50%", top: "50%", transform: "translate(-50%, -50%)" };
  if (box) {
    const cardHeight = cardRef.current?.offsetHeight ?? 220;
    const left = Math.min(Math.max(box.left, 16), window.innerWidth - cardWidth - 16);
    const top = Math.min(Math.max(box.top, 16), window.innerHeight - cardHeight - 16);
    const below = box.top + box.height + PADDING + GAP;
    const above = box.top - PADDING - GAP - cardHeight;
    const right = box.left + box.width + PADDING + GAP;
    const leftSide = box.left - PADDING - GAP - cardWidth;
    if (below + cardHeight < window.innerHeight - 16) cardStyle = { left, top: below };
    else if (above > 16) cardStyle = { left, top: above };
    else if (right + cardWidth < window.innerWidth - 16) cardStyle = { left: right, top };
    else if (leftSide > 16) cardStyle = { left: leftSide, top };
    else cardStyle = { right: 16, bottom: 16 };
  }

  return (
    <div role="dialog" aria-modal="true" aria-label="Guided tour" className="fixed inset-0 z-[100]">
      {box ? (
        <div
          className="pointer-events-none absolute rounded-2xl ring-2 ring-white/90 transition-all duration-300 ease-out"
          style={{
            top: box.top - PADDING,
            left: box.left - PADDING,
            width: box.width + PADDING * 2,
            height: box.height + PADDING * 2,
            boxShadow: `0 0 0 9999px ${MASK_COLOUR}`,
          }}
        />
      ) : (
        <div className="absolute inset-0" style={{ background: MASK_COLOUR }} />
      )}

      <div className="absolute inset-0" />
      <div
        ref={cardRef}
        className={cn(
          "absolute bg-white p-5 text-ink shadow-2xl",
          mobile
            ? "inset-x-0 bottom-0 rounded-t-3xl pb-[max(1.25rem,env(safe-area-inset-bottom))] animate-sheet-up"
            : "rounded-3xl transition-all duration-300 ease-out",
        )}
        style={mobile ? undefined : { width: cardWidth, ...cardStyle }}
      >
        {mobile && <span aria-hidden className="mx-auto -mt-2 mb-3 block h-1 w-10 rounded-full bg-line" />}
        <div className="flex items-start justify-between gap-3">
          <p className="text-sm font-semibold text-brand">
            Step {index + 1} of {steps.length}
          </p>
          <button
            onClick={finish}
            aria-label="Close the tour"
            className="-mr-2 -mt-2 grid size-11 cursor-pointer place-items-center rounded-full text-mute hover:bg-surface sm:-mr-1 sm:-mt-1 sm:size-8"
          >
            <X size={18} />
          </button>
        </div>

        <h2 className="mt-1 font-display text-xl font-semibold text-brand-dark">{step.title}</h2>
        <p className="mt-2 leading-relaxed text-mute">{step.text}</p>

        <div className="mt-5 flex items-center justify-between gap-3">
          <div className="flex gap-1.5" aria-hidden>
            {steps.map((s, i) => (
              <span
                key={s.target}
                className={cn("h-1.5 rounded-full transition-all", i === index ? "w-5 bg-brand" : "w-1.5 bg-line")}
              />
            ))}
          </div>

          <div className="flex items-center gap-2">
            {index === 0 ? (
              <button onClick={finish} className="min-h-11 cursor-pointer px-2 text-sm font-semibold text-mute hover:text-ink sm:min-h-0">
                Skip tour
              </button>
            ) : (
              <button
                onClick={() => setIndex(index - 1)}
                className="min-h-11 cursor-pointer rounded-full px-3 py-2 text-sm font-semibold text-brand-dark hover:bg-surface sm:min-h-0"
              >
                Back
              </button>
            )}
            <button
              ref={nextButtonRef}
              onClick={() => (isLast ? finish() : setIndex(index + 1))}
              className="min-h-11 cursor-pointer rounded-full bg-brand px-5 py-2 text-sm font-semibold text-white hover:bg-brand-dark sm:min-h-0 sm:px-4"
            >
              {isLast ? "Got it" : "Next"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
