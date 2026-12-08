"use client";

import Link from "next/link";
import { useRef, useState, useEffect } from "react";
import {
  ArrowLeft,
  ArrowRight,
  BookOpen,
  Check,
  ChevronLeft,
  ChevronRight,
  CircleCheck,
  ExternalLink,
  Info,
  Minus,
  Plus, ChevronDown,
  MessageCircleQuestion, Download, List, FileText, FlaskConical, Upload, GitCompare, History, Mail, MoreHorizontal, ListChecks
} from "lucide-react";

import Tooltip from "./ui/Tooltip";
import type { Analysis, Clause, TopicCorrection } from "@/lib/notice-types";
import { STATUS, STATUS_ORDER } from "@/lib/status";
import { cn } from "@/lib/cn";
import { errorMessage, getPreferences, setClauseReviewed } from "@/lib/api";
import AskClauseGuard from "@/components/lease/AskClauseGuard";
import PageTour from "@/components/PageTour";
import { REVIEW_LEASE_TOUR, REVIEW_TOUR, SAMPLE_TOUR, REVIEW_ACTIONS_TOUR, REVIEW_CHANGES_TOUR } from "@/lib/tours";
import ReviewSummary from "@/components/review/ReviewSummary";
import MobileSummary from "@/components/review/MobileSummary";
import ClauseSheet from "@/components/review/ClauseSheet";
import { loadViewPreference, saveViewPreference, type ReviewView } from "@/lib/viewPreference";
import LeaseScrollBar from "./review/LeaseScrollBar";
import AddToEmailButton from "./review/AddToEmailButton";
import LandlordEmailPanel from "./review/LandlordEmailPanel";
import UploadVersionDialog from "./review/UploadVersionDialog";
import VersionSwitcher from "./review/VersionSwitcher";
import WhatChanged from "./review/WhatChanged";
import TopicFeedback from "./review/TopicFeedback";
import LeaseActionList from "./review/LeaseActionList";
import { actionCount } from "@/lib/actionList";
import { fmtDate } from "@/lib/format";
import { loadRaised, saveRaised } from "@/lib/raisedClauses";
import { SAMPLE_ID, isSampleId } from "@/lib/sample-lease";
import { useAuth } from "@/components/auth/AuthProvider";
import { downloadLeaseReport } from "@/components/lease/LeaseReport";

type WorkspaceView = ReviewView | "changes" | "actions";

export default function ReviewWorkspace({ analysis }: { analysis: Analysis }) {
  const versions = analysis.versions ?? [];
  const latestVersion = versions[versions.length - 1];
  const isLatest = !latestVersion || latestVersion.id === analysis.id;
  const versionIndex = versions.findIndex((v) => v.id === analysis.id);
  const previousVersion = versionIndex > 0 ? versions[versionIndex - 1] : null;
  const currentVersion = versions[versionIndex];
  const [emailIds, setEmailIds] = useState<string[]>([]);
  const [emailOpen, setEmailOpen] = useState(false);
  const [emailToast, setEmailToast] = useState(0);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const { user } = useAuth();

  async function downloadReport() {
    setDownloading(true);
    await downloadLeaseReport({ ...analysis, clauses }, user?.displayName || "User", user?.email || "");
    setDownloading(false);
  }
  const [raised, setRaised] = useState(() => loadRaised(analysis.id));
  const [clauses, setClauses] = useState<Clause[]>(analysis.clauses);
  const issues = [...clauses.filter((c) => c.status === "red"), ...clauses.filter((c) => c.status === "amber")];
  const firstClause = issues[0] ?? clauses[0];
  const [actionError, setActionError] = useState("");
  const [chatOpen, setChatOpen] = useState(false);
  const [chatClause, setChatClause] = useState<Clause | null>(null);
  function askAbout(clause: Clause) {
    setChatClause(clause);
    setChatOpen(true);
  }
  const [wantedClause] = useState(() => {
    const wanted = typeof window === "undefined" ? null : new URLSearchParams(window.location.search).get("clause");
    return clauses.find((c) => c.id === wanted) ?? null;
  });
  const initialClause = wantedClause ?? firstClause;
  const [view, setView] = useState<WorkspaceView>(() => {
    if (wantedClause) return "lease";
    const wanted = typeof window === "undefined" ? null : new URLSearchParams(window.location.search).get("view");
    if (wanted === "actions" && analysis.actionList) return "actions";
    return wanted === "changes" && previousVersion ? "changes" : loadViewPreference();
  });
  const [selectedId, setSelectedId] = useState<string | null>(initialClause?.id ?? null);
  const [page, setPage] = useState(initialClause?.page ?? 1);
  const [zoom, setZoom] = useState(100);
  const [detailed, setDetailed] = useState(false);
  const panelRef = useRef<HTMLDivElement>(null);
  const gridRef = useRef<HTMLDivElement>(null);
  const leaseScrollRef = useRef<HTMLDivElement>(null);
  const centreNextScroll = useRef(false);
  const [jumps, setJumps] = useState(0);
  const [sheetOpen, setSheetOpen] = useState(false);
  const [leaseTab, setLeaseTab] = useState<"document" | "issues">("document");
  const [moreOpen, setMoreOpen] = useState(false);

  useEffect(() => {
    const grid = gridRef.current;
    if (!grid) return;
    const MIN_HEIGHT = 360;
    function fit() {
      if (!grid) return;
      if (window.innerWidth < 1024) {
        grid.style.height = "";
        return;
      }
      grid.style.height = `${MIN_HEIGHT}px`;
      const top = grid.getBoundingClientRect().top + window.scrollY;
      const root = grid.parentElement;
      let below = root ? root.getBoundingClientRect().bottom - grid.getBoundingClientRect().bottom : 0;
      for (let el = root?.parentElement; el && el !== document.documentElement; el = el.parentElement) {
        const style = getComputedStyle(el);
        below += parseFloat(style.paddingBottom) + parseFloat(style.borderBottomWidth);
      }
      grid.style.height = `${Math.max(MIN_HEIGHT, Math.floor(window.innerHeight - top - below))}px`;
    }
    fit();
    window.addEventListener("resize", fit);
    return () => window.removeEventListener("resize", fit);
  }, [view, raised]);

  const selected = clauses.find((c) => c.id === selectedId) ?? null;
  const selectedIssue = issues.findIndex((c) => c.id === selectedId);
  const pageCount = Math.max(analysis.pageCount || 1, ...clauses.map((c) => c.page || 1));
  const clausesOnPage = clauses.filter((c) => c.page === page);
  const countOf = (status: Clause["status"]) => clauses.filter((c) => c.status === status).length;

  useEffect(() => {
    getPreferences()
      .then((prefs) => setDetailed(prefs.explanationDetail === "detailed"))
      .catch(() => undefined);
  }, []);

  useEffect(() => {
    if (!selectedId || view !== "lease") return;
    const block = centreNextScroll.current ? "center" : "nearest";
    centreNextScroll.current = false;
    document.getElementById(`clause-${selectedId}`)?.scrollIntoView({ behavior: "smooth", block });
  }, [selectedId, page, view, jumps]);

  function isOnScreen(id: string) {
    const element = document.getElementById(`clause-${id}`);
    const box = leaseScrollRef.current?.getBoundingClientRect();
    if (!element || !box) return false;
    const rect = element.getBoundingClientRect();
    return rect.top >= box.top && rect.bottom <= box.bottom;
  }

  function jumpTo(status: Clause["status"]) {
    const matching = clauses.filter((c) => c.status === status);
    if (matching.length === 0) return;
    const at = matching.findIndex((c) => c.id === selectedId);
    if (at >= 0 && !isOnScreen(matching[at].id)) {
      selectClause(matching[at]);
      return;
    }
    selectClause(matching[(at + 1) % matching.length]);
  }

  async function toggleReviewed(clause: Clause) {
    const reviewed = !clause.reviewed;
    setActionError("");
    setClauses((prev) => prev.map((c) => (c.id === clause.id ? { ...c, reviewed } : c)));
    try {
      await setClauseReviewed(analysis.id, clause.id, reviewed);
      if (reviewed && issues.some((c) => c.id === clause.id) && issues.every((c) => c.id === clause.id || c.reviewed)) {
        setSheetOpen(false);
        setAllDone(true);
      }
    } catch (err) {
      setClauses((prev) => prev.map((c) => (c.id === clause.id ? { ...c, reviewed: !reviewed } : c)));
      setActionError(errorMessage(err, "That change didn't save. Try again."));
    }
  }

  const [correctId, setCorrectId] = useState<string | null>(null);
  const [allDone, setAllDone] = useState(false);

  function correctClause(clause: Clause) {
    setCorrectId(clause.id);
    openInLease(clause);
  }

  function saveCorrection(clause: Clause, correction: TopicCorrection) {
    setClauses((prev) => prev.map((c) => (c.id === clause.id ? { ...c, correction } : c)));
  }

  function changeView(next: WorkspaceView) {
    setView(next);
  }

  function openEmail(preset?: string[]) {
    const highRisk = clauses.filter((c) => c.status === "red").map((c) => c.id);
    setEmailIds(preset ?? (emailIds.length > 0 ? emailIds : highRisk));
    setEmailOpen(true);
  }

  function toggleEmail(clause: Clause) {
    const adding = !emailIds.includes(clause.id);
    setEmailIds(adding ? [...emailIds, clause.id] : emailIds.filter((id) => id !== clause.id));
    setEmailToast(adding ? emailIds.length + 1 : 0);
  }

  useEffect(() => {
    if (!emailToast) return;
    const timer = setTimeout(() => setEmailToast(0), 5000);
    return () => clearTimeout(timer);
  }, [emailToast]);

  function markEmailSent(sent: Clause[]) {
    setRaised(saveRaised(analysis.id, sent));
    setEmailIds([]);
    setEmailOpen(false);
  }

  const canEmail = (clause: Clause) => isLatest && (clause.status === "red" || clause.status === "amber");

  function openInLease(clause: Clause) {
    centreNextScroll.current = true;
    changeView("lease");
    setSelectedId(clause.id);
    setPage(clause.page);
    requestAnimationFrame(() =>
      document.getElementById("lease-view")?.scrollIntoView({ behavior: "smooth", block: "start" }),
    );
  }

  function issueList(onPick: (clause: Clause) => void, list: Clause[] = issues) {
    return (
      <ul className="row-in divide-y divide-line">
        {list.map((clause) => {
          const index = issues.indexOf(clause);
          const style = STATUS[clause.status];
          return (
            <li key={clause.id}>
              <button
                type="button"
                onClick={() => onPick(clause)}
                className={cn("flex min-h-[60px] w-full cursor-pointer items-center gap-3 px-4 py-2.5 text-left transition-colors active:bg-surface", clause.id === selectedId && "bg-brand-soft/60")}
              >
                <span className={cn("grid size-8 shrink-0 place-items-center rounded-full text-white", style.solid)} aria-hidden>
                  <style.Icon size={16} />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block text-xs text-mute">
                    Issue {index + 1} · Clause {clause.number} · page {clause.page}
                  </span>
                  <span className="block truncate font-semibold text-ink">{clause.title}</span>
                </span>
                {clause.reviewed ? <Check size={18} className="shrink-0 text-ok" aria-label="Reviewed" /> : <ChevronRight size={18} className="shrink-0 text-mute" aria-hidden />}
              </button>
            </li>
          );
        })}
      </ul>
    );
  }

  function selectClause(clause: Clause) {
    setSelectedId(clause.id);
    setPage(clause.page);
    setJumps((n) => n + 1);
    if (window.innerWidth < 1024) setSheetOpen(true);
  }

  return (
    <div className="mx-auto max-w-[1400px] pb-24 md:pb-0">
      {isSampleId(analysis.id) && (
        <div className="mb-4 flex items-center gap-3 rounded-2xl border border-[#bfe0e2] bg-brand-soft py-2 pl-4 pr-2 text-sm text-brand-dark md:mb-5 md:flex-wrap md:py-3 md:pr-4">
          <FlaskConical size={18} className="shrink-0 text-brand" />
          <p className="min-w-0 flex-1 md:flex-none">
            <b className="font-semibold">Sample lease.</b>
            <span className="hidden md:inline"> Explore freely, nothing here is saved.</span>
          </p>
          <div className="flex shrink-0 items-center gap-1 md:ml-auto md:gap-4">
            <Link href="/dashboard" className="inline-flex min-h-[45px] min-w-[45px] items-center justify-center px-2 font-semibold underline underline-offset-4 md:min-h-0 md:min-w-0 md:px-0">
              <span className="md:hidden">Exit</span>
              <span className="hidden md:inline">Exit sample</span>
            </Link>
            <Link href="/lease/new" data-tour="sample-own" className="inline-flex min-h-[45px] items-center gap-2 rounded-full bg-brand-dark px-4 font-semibold text-white hover:bg-brand md:min-h-0 md:py-2">
              <Upload size={15} />
              <span className="md:hidden">My lease</span>
              <span className="hidden md:inline">Check my own lease</span>
            </Link>
          </div>
        </div>
      )}

      {!isLatest && latestVersion && (
        <div className="mb-5 flex flex-wrap items-center gap-3 rounded-2xl border border-[#bfe0e2] bg-brand-soft px-4 py-3 text-sm text-brand-dark">
          <History size={18} className="shrink-0 text-brand" />
          <p>
            <b className="font-semibold">You are viewing an older version.</b> Version {currentVersion?.version}, uploaded{" "}
            {fmtDate(analysis.createdAt.slice(0, 10))}. It's kept for your records.
          </p>
          <Link href={`/lease/${latestVersion.id}`} className="ml-auto inline-flex items-center gap-2 rounded-full bg-brand-dark px-4 py-2 font-semibold text-white hover:bg-brand">
            Go to latest version
            <ArrowRight size={15} aria-hidden />
          </Link>
        </div>
      )}

      <div className="flex items-center justify-between gap-4">
        <div className="flex min-w-0 flex-1 items-center gap-3">
          <Tooltip text="Back to my leases" side="bottom" className="shrink-0">
            <Link
              href="/lease"
              aria-label="Back to my leases"
              className="grid size-[45px] place-items-center rounded-full border border-line bg-white text-brand-dark hover:bg-brand-soft md:size-9"
            >
              <ArrowLeft size={17} />
            </Link>
          </Tooltip>
          <div className="min-w-0">
            <p className="hidden text-xs font-medium uppercase tracking-wide text-mute md:block">Lease review</p>
            <h1 title={analysis.fileName} className="truncate font-display text-lg font-semibold text-brand-dark md:text-xl">{analysis.fileName}</h1>
            {versions.length > 1 && <VersionSwitcher analysis={analysis} versions={versions} onUpload={() => setUploadOpen(true)} />}
          </div>
        </div>
        <div className="relative shrink-0 md:hidden">
          <button
            type="button"
            onClick={() => setMoreOpen(!moreOpen)}
            aria-label="More options"
            aria-expanded={moreOpen}
            className="grid size-[45px] cursor-pointer place-items-center rounded-full border border-line bg-white text-brand-dark"
          >
            <MoreHorizontal size={20} />
          </button>
          {moreOpen && (
            <>
              <button type="button" aria-label="Close menu" tabIndex={-1} onClick={() => setMoreOpen(false)} className="fixed inset-0 z-40 cursor-default" />
              <div role="menu" className="absolute right-0 top-full z-50 mt-2 w-60 animate-pop-in rounded-2xl border border-line bg-white p-2 shadow-xl">
                {isLatest && issues.length > 0 && view === "lease" && (
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      setMoreOpen(false);
                      openEmail();
                    }}
                    className="flex min-h-12 w-full cursor-pointer items-center gap-3 rounded-xl px-3 font-semibold text-ink hover:bg-surface"
                  >
                    <Mail size={18} className="text-brand" />
                    Email landlord
                    {emailIds.length > 0 && <span className="ml-auto grid min-w-6 place-items-center rounded-full bg-brand-dark px-1.5 text-xs text-white">{emailIds.length}</span>}
                  </button>
                )}
                <button
                  type="button"
                  role="menuitem"
                  disabled={downloading}
                  onClick={async () => {
                    await downloadReport();
                    setMoreOpen(false);
                  }}
                  className="flex min-h-12 w-full cursor-pointer items-center gap-3 rounded-xl px-3 font-semibold text-ink hover:bg-surface disabled:opacity-60"
                >
                  <Download size={18} className="text-brand" />
                  {downloading ? "Preparing PDF…" : "Download report"}
                </button>
                <Link role="menuitem" href={`/lease/${analysis.id}/report`} className="flex min-h-12 items-center gap-3 rounded-xl px-3 font-semibold text-ink hover:bg-surface">
                  <FileText size={18} className="text-brand" />
                  Full report
                </Link>
                {isLatest && (
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      setMoreOpen(false);
                      setUploadOpen(true);
                    }}
                    className="flex min-h-12 w-full cursor-pointer items-center gap-3 rounded-xl px-3 font-semibold text-ink hover:bg-surface"
                  >
                    <Upload size={18} className="text-brand" />
                    Upload updated lease
                  </button>
                )}
              </div>
            </>
          )}
        </div>
        <div className="hidden shrink-0 items-center gap-2 md:flex">
          {isLatest && issues.length > 0 && (
            <button
              type="button"
              data-tour="email-landlord"
              onClick={() => openEmail()}
              title="Email landlord"
              className="relative inline-flex h-9 shrink-0 cursor-pointer items-center justify-center gap-1.5 rounded-full border border-line bg-white px-4 text-sm font-semibold text-brand-dark shadow-soft transition-colors hover:border-brand hover:bg-brand-soft max-xl:w-9 max-xl:px-0"
            >
              <Mail size={15} aria-hidden />
              <span className="max-xl:sr-only">Email landlord</span>
              {emailIds.length > 0 && (
                <span className="grid min-w-5 place-items-center rounded-full bg-brand-dark px-1.5 text-xs text-white max-xl:absolute max-xl:-right-1.5 max-xl:-top-1.5">{emailIds.length}</span>
              )}
            </button>
          )}
          {isLatest && (
            <button
              type="button"
              data-tour="upload-updated"
              onClick={() => setUploadOpen(true)}
              title="Upload updated lease"
              className="inline-flex h-9 shrink-0 cursor-pointer items-center justify-center gap-1.5 rounded-full border border-line bg-white px-4 text-sm font-semibold text-brand-dark shadow-soft transition-colors hover:border-brand hover:bg-brand-soft max-xl:w-9 max-xl:px-0"
            >
              <Upload size={15} />
              <span className="max-xl:sr-only">Upload updated lease</span>
            </button>
          )}
          <button
            type="button"
            onClick={downloadReport}
            disabled={downloading}
            title="Download report"
            className="inline-flex h-9 shrink-0 cursor-pointer items-center justify-center gap-1.5 rounded-full border border-line bg-white px-4 text-sm font-semibold text-brand-dark shadow-soft transition-colors hover:border-brand hover:bg-brand-soft disabled:cursor-wait disabled:opacity-60 max-xl:w-9 max-xl:px-0"
          >
            <Download size={15} aria-hidden />
            <span className="max-xl:sr-only">{downloading ? "Preparing…" : "Download report"}</span>
          </button>
          <Link
            href={`/lease/${analysis.id}/report`}
            data-tour="view-full-report"
            className="inline-flex h-9 shrink-0 items-center gap-1.5 rounded-full bg-brand-dark px-4 text-sm font-semibold text-white hover:bg-brand"
          >
            Full report
            <ArrowRight size={15} aria-hidden />
          </Link>
        </div>
        {view === "summary" && analysis.id === SAMPLE_ID ? (
          <PageTour key="sample" tourId="sample" steps={SAMPLE_TOUR} />
        ) : view === "summary" ? (
          <PageTour key="summary" tourId="review" steps={REVIEW_TOUR} />
        ) : view === "lease" ? (
          <PageTour key="lease" tourId="review-lease" steps={REVIEW_LEASE_TOUR} />
        ) : view === "actions" ? (
          <PageTour key="actions" tourId="review-actions" steps={REVIEW_ACTIONS_TOUR} />
        ) : view === "changes" ? (
          <PageTour key="changes" tourId="review-changes" steps={REVIEW_CHANGES_TOUR} />
        ) : null}
      </div>

      <div role="note" aria-label="Important" className="mt-4 flex flex-wrap items-center gap-x-5 gap-y-1 rounded-[24px] border border-[#d5dde1] bg-[#eef2f4] px-5 py-3 text-sm md:mt-3">
        <span className="inline-flex items-center gap-2.5 font-bold text-ink">
          <Info size={20} className="text-neu" />
          Not legal advice
        </span>
        <p className="w-full text-ink/85 sm:w-auto sm:min-w-0 sm:flex-1">ClauseGuard gives automated, informational analysis. It is not legal advice.</p>
      </div>

      <div className="sticky top-16 z-30 -mx-4 mt-2 flex flex-col gap-3 bg-[#f7fbfb]/90 px-4 py-2 backdrop-blur md:static md:mx-0 md:mt-3 md:flex-row md:flex-wrap md:items-center md:bg-transparent md:p-0 md:backdrop-blur-none">
        <ViewSwitch view={view} onChange={changeView} showChanges={Boolean(previousVersion)} showActions={Boolean(analysis.actionList)} />
        <SummaryBar
          counts={{ red: countOf("red"), amber: countOf("amber"), green: countOf("green"), grey: countOf("grey") }}
          activeStatus={selected?.status ?? null}
          showJump={view === "lease"}
          onJump={(status) => {
            if (view !== "lease") changeView("lease");
            jumpTo(status);
          }}
          checked={issues.filter((c) => c.reviewed).length}
          total={view === "lease" ? 0 : issues.length}
          onCheckNext={() => openInLease(issues.find((c) => !c.reviewed) ?? issues[0])}
        />
      </div>

      {raised && isLatest && view !== "changes" && (
        <div className="mt-4 flex animate-pop-in flex-wrap items-center gap-3 rounded-2xl border border-line bg-white px-4 py-3 text-sm shadow-soft">
          <span className="grid size-9 shrink-0 place-items-center rounded-full bg-ok-bg text-ok">
            <Mail size={17} aria-hidden />
          </span>
          <p className="min-w-0 flex-1 basis-64">
            <b className="font-semibold text-ink">
              You raised {raised.clauses.length} {raised.clauses.length === 1 ? "clause" : "clauses"} with your landlord.
            </b>{" "}
            <span className="text-mute">When they send back a new copy, upload it here and we will show you what changed.</span>
          </p>
          <button
            type="button"
            onClick={() => setUploadOpen(true)}
            className="inline-flex min-h-10 cursor-pointer items-center gap-2 rounded-xl bg-brand px-4 font-semibold text-white hover:bg-brand-dark"
          >
            <Upload size={15} aria-hidden />
            Upload updated lease
          </button>
        </div>
      )}

      {view === "changes" && previousVersion && (
        <div className="animate-fade-in">
          <WhatChanged analysis={analysis} previousVersion={previousVersion} onOpenClause={openInLease} onEmail={openEmail} />
        </div>
      )}

      {view === "summary" && (
        <div className="animate-fade-in">
          <MobileSummary
            analysis={analysis}
            clauses={clauses}
            onOpenClause={openInLease}
            onAskClause={askAbout}
            emailIds={isLatest ? emailIds : undefined}
            onToggleEmail={isLatest ? toggleEmail : undefined}
            onToggleReviewed={toggleReviewed}
          />
          <div className="hidden md:block">
            <ReviewSummary
              analysis={analysis}
              clauses={clauses}
              onOpenClause={openInLease}
              onAskClause={askAbout}
              emailIds={isLatest ? emailIds : undefined}
              onToggleEmail={isLatest ? toggleEmail : undefined}
              actionCount={analysis.actionList ? actionCount(analysis.actionList) : null}
              topCount={analysis.topActions?.length ?? 0}
              onShowActions={() => changeView("actions")}
            />
          </div>
        </div>
      )}

      {view === "actions" && analysis.actionList && (
        <div className="mt-4 animate-fade-in">
          <LeaseActionList actionList={analysis.actionList} topActions={analysis.topActions} clauses={clauses} onView={openInLease} onCorrect={correctClause} />
        </div>
      )}

      {view === "lease" && (
        <div id="lease-view" ref={gridRef} className="mt-3 grid animate-fade-in scroll-mt-20 grid-cols-1 gap-4 max-md:pb-20 lg:grid-cols-[minmax(0,1fr)_400px] lg:grid-rows-[minmax(0,1fr)] xl:grid-cols-[minmax(0,1fr)_460px]">
          <div className="flex items-center gap-2 md:hidden">
            <div role="tablist" aria-label="Show" data-tour="lease-tabs" className="relative grid min-w-0 flex-1 grid-cols-2 rounded-full border border-line bg-white p-1 shadow-soft">
              <span
                aria-hidden
                className={cn("absolute inset-y-1 left-1 w-[calc(50%-0.25rem)] rounded-full bg-brand-dark transition-transform duration-300 ease-out motion-reduce:transition-none", leaseTab === "issues" && "translate-x-full")}
              />
              {(["document", "issues"] as const).map((tab) => (
                <button
                  key={tab}
                  type="button"
                  role="tab"
                  aria-selected={leaseTab === tab}
                  onClick={() => setLeaseTab(tab)}
                  className={cn("relative flex min-h-11 cursor-pointer items-center justify-center gap-2 rounded-full text-sm font-semibold transition-colors duration-300", leaseTab === tab ? "text-white" : "text-mute")}
                >
                  {tab === "document" ? (
                    <>
                      <FileText size={16} aria-hidden />
                      Document
                    </>
                  ) : (
                    <>
                      <ListChecks size={16} aria-hidden />
                      Issues
                      {issues.length > 0 && (
                        <span className={cn("grid min-w-5 place-items-center rounded-full px-1.5 text-xs text-white", issues.some((c) => c.status === "red") ? "bg-bad-solid" : "bg-warn-solid")}>
                          {issues.length - issues.filter((c) => c.reviewed).length}
                        </span>
                      )}
                    </>
                  )}
                </button>
              ))}
            </div>
            <button
              type="button"
              onClick={() => setChatOpen(!chatOpen)}
              aria-expanded={chatOpen}
              aria-label="Ask ClauseGuard"
              className="grid size-[45px] shrink-0 cursor-pointer place-items-center rounded-full bg-brand-soft text-brand-dark transition-transform active:scale-90"
            >
              <MessageCircleQuestion size={19} />
            </button>
          </div>

          {leaseTab === "issues" && (
            <div className="animate-fade-up overflow-hidden rounded-2xl border border-line bg-white shadow-soft md:hidden">
              {issues.length > 0 ? (
                <>
                  <div className="border-b border-line p-4">
                    <p className="flex items-baseline justify-between text-sm text-mute">
                      <span className="font-display text-lg font-semibold text-brand-dark">Issues to check</span>
                      <span>
                        <b className="font-semibold text-ink">{issues.filter((c) => c.reviewed).length}</b> of {issues.length} checked
                      </span>
                    </p>
                    <div className="mt-2 h-2 overflow-hidden rounded-full bg-surface" aria-hidden>
                      <div className="h-full rounded-full bg-brand transition-[width] duration-700 ease-out motion-reduce:transition-none" style={{ width: `${(issues.filter((c) => c.reviewed).length / issues.length) * 100}%` }} />
                    </div>
                    {issues.some((c) => !c.reviewed) && (
                      <button
                        type="button"
                        onClick={() => {
                          setLeaseTab("document");
                          selectClause(issues.find((c) => !c.reviewed) ?? issues[0]);
                        }}
                        className="group mt-4 flex min-h-12 w-full cursor-pointer items-center justify-center gap-2 rounded-2xl bg-brand-dark font-semibold text-white transition-transform active:scale-[0.97]"
                      >
                        Check next issue
                        <ChevronRight size={18} aria-hidden className="transition-transform duration-200 group-active:translate-x-1" />
                      </button>
                    )}
                  </div>
                  {(["red", "amber"] as const).map((status) => {
                    const group = issues.filter((c) => c.status === status);
                    if (group.length === 0) return null;
                    return (
                      <div key={status}>
                        <div className="px-4 pb-1 pt-4">
                          <p className={cn("flex items-center gap-2 text-sm font-semibold", STATUS[status].text)}>
                            <span className={cn("size-2.5 rounded-full", STATUS[status].solid)} aria-hidden />
                            {STATUS[status].label} · {group.length}
                          </p>
                          <p className="pl-[18px] text-xs text-mute">{STATUS[status].hint}</p>
                        </div>
                        {issueList((clause) => {
                          setLeaseTab("document");
                          selectClause(clause);
                        }, group)}
                      </div>
                    );
                  })}
                </>
              ) : (
                <p className="px-4 py-6 text-center text-sm text-mute">No issues found in this lease.</p>
              )}
            </div>
          )}

          {leaseTab === "document" && (
            <div className="flex animate-fade-up items-center gap-1 rounded-2xl border border-line bg-white p-1 shadow-soft md:hidden">
              <button
                type="button"
                aria-label="Previous page"
                disabled={page === 1}
                onClick={() => setPage(page - 1)}
                className="grid size-[45px] shrink-0 cursor-pointer place-items-center rounded-full text-brand-dark transition-transform active:scale-90 disabled:cursor-default disabled:opacity-30"
              >
                <ChevronLeft size={20} />
              </button>
              <p key={page} className="min-w-0 flex-1 animate-fade-up text-center text-sm text-mute">
                Page <b className="font-semibold text-ink">{page}</b> of {pageCount}
              </p>
              <button
                type="button"
                aria-label="Next page"
                disabled={page >= pageCount}
                onClick={() => setPage(page + 1)}
                className="grid size-[45px] shrink-0 cursor-pointer place-items-center rounded-full bg-brand-dark text-white transition-transform active:scale-90 disabled:cursor-default disabled:opacity-30"
              >
                <ChevronRight size={20} />
              </button>
            </div>
          )}

          <section
            data-tour="annotated-lease"
            aria-label="Annotated lease"
            className={cn("flex min-h-0 min-w-0 animate-fade-up flex-col overflow-hidden rounded-3xl border border-line bg-[#e7ecee]", leaseTab === "issues" && "max-md:hidden")}
          >
            <div className="relative flex shrink-0 flex-wrap items-center justify-center gap-3 border-b border-line bg-white px-2 py-1.5 max-md:hidden md:justify-between md:px-4 md:py-2">
              <span className="absolute inset-x-0 bottom-0 h-[3px] bg-line md:hidden" aria-hidden>
                <span className="block h-full rounded-r-full bg-brand transition-[width] duration-500 ease-out motion-reduce:transition-none" style={{ width: `${(page / pageCount) * 100}%` }} />
              </span>
              <div className="flex items-center gap-1">
                <IconButton label="Previous page" disabled={page === 1} onClick={() => setPage(page - 1)}>
                  <ChevronLeft size={18} />
                </IconButton>
                <span className="min-w-24 text-center text-sm font-semibold">
                  Page {page} of {pageCount}
                </span>
                <IconButton label="Next page" disabled={page >= pageCount} onClick={() => setPage(page + 1)}>
                  <ChevronRight size={18} />
                </IconButton>
              </div>

              <div className="hidden items-center gap-1 md:flex">
                <IconButton label="Zoom out" disabled={zoom <= 80} onClick={() => setZoom(zoom - 10)}>
                  <Minus size={16} />
                </IconButton>
                <span className="w-12 text-center text-sm font-semibold">{zoom}%</span>
                <IconButton label="Zoom in" disabled={zoom >= 140} onClick={() => setZoom(zoom + 10)}>
                  <Plus size={16} />
                </IconButton>
              </div>

            </div>

            <div className="flex min-h-0 flex-1 gap-3 p-3 sm:p-6 sm:pr-3">
              <div className="min-h-0 min-w-0 flex-1 overflow-auto lg:[scrollbar-width:none] lg:[&::-webkit-scrollbar]:hidden" id="lease-scroll" ref={leaseScrollRef}>
                <article
                  key={page}
                  className="mx-auto flex min-h-[560px] max-w-[680px] animate-fade-in flex-col bg-white px-6 py-8 font-serif text-[#1d2a30] shadow-[0_1px_2px_rgb(0_0_0/0.06),0_12px_32px_-8px_rgb(10_59_67/0.25)] sm:px-14 sm:py-12"
                  style={{ fontSize: `${(15 * zoom) / 100}px`, lineHeight: 1.75 }}
                >
                  <header className="mb-8 flex items-baseline justify-between border-b border-[#d9e0e3] pb-3 font-sans text-xs text-mute">
                    <span>Residential Tenancy Agreement</span>
                    <span className="truncate pl-4">{analysis.fileName}</span>
                  </header>

                  <div className="flex-1 space-y-6 pl-8 sm:pl-10">
                    {clauses.length === 0 && (
                      <p className="italic text-mute">No clauses were found in this document.</p>
                    )}
                    {clauses.length > 0 && clausesOnPage.length === 0 && (
                      <p className="italic text-mute">No clauses start on this page.</p>
                    )}

                    {clausesOnPage.map((clause, index) => (
                      <LeaseClause
                        key={clause.id}
                        index={index}
                        clause={clause}
                        isSelected={selected?.id === clause.id}
                        onSelect={() => selectClause(clause)}
                      />
                    ))}
                  </div>

                  <footer className="mt-10 text-center font-sans text-xs text-mute">
                    {page} / {pageCount}
                  </footer>
                </article>
              </div>
              <LeaseScrollBar
                scrollRef={leaseScrollRef}
                clauses={clausesOnPage}
                selectedId={selectedId}
                measureKey={`${page}-${zoom}-${clausesOnPage.map((c) => c.id + c.status).join()}`}
                onSelect={selectClause}
              />
            </div>
          </section>

          {leaseTab === "document" && (
            <nav aria-label="Pages" className="flex items-center justify-between rounded-2xl border border-line bg-white px-1.5 py-1 shadow-soft md:hidden">
              <button
                type="button"
                disabled={page === 1}
                onClick={() => {
                  setPage(page - 1);
                  document.getElementById("lease-view")?.scrollIntoView({ behavior: "smooth", block: "start" });
                }}
                className="flex min-h-[45px] cursor-pointer items-center gap-1 rounded-full px-3 text-sm font-semibold text-brand-dark transition-transform active:scale-95 disabled:cursor-default disabled:opacity-30"
              >
                <ChevronLeft size={18} />
                Previous
              </button>
              <span key={page} className="animate-pop-in text-sm text-mute">
                Page <b className="font-semibold text-ink">{page}</b> of {pageCount}
              </span>
              <button
                type="button"
                disabled={page >= pageCount}
                onClick={() => {
                  setPage(page + 1);
                  document.getElementById("lease-view")?.scrollIntoView({ behavior: "smooth", block: "start" });
                }}
                className="flex min-h-[45px] cursor-pointer items-center gap-1 rounded-full px-3 text-sm font-semibold text-brand-dark transition-transform active:scale-95 disabled:cursor-default disabled:opacity-30"
              >
                Next
                <ChevronRight size={18} />
              </button>
            </nav>
          )}

          <aside
            ref={panelRef}
            data-tour="clause-details"
            aria-label="Clause details"
            className="hidden min-h-0 scroll-mt-6 flex-col lg:flex lg:overflow-hidden"
          >
            {actionError && (
              <p role="alert" className="mb-3 rounded-xl border border-bad-line bg-bad-bg p-3 text-sm text-bad">{actionError}</p>
            )}
            {selected ? (
              <ClausePanel
                key={selected.id}
                clause={selected}
                issues={issues}
                detailed={detailed}
                onSelect={selectClause}
                onAsk={() => askAbout(selected)}
                onToggleReviewed={() => toggleReviewed(selected)}
                analysisId={analysis.id}
                startCorrection={correctId === selected.id}
                onCorrected={(correction) => saveCorrection(selected, correction)}
                inEmail={emailIds.includes(selected.id)}
                onToggleEmail={canEmail(selected) ? () => toggleEmail(selected) : undefined}
              />
            ) : (
              <div className="rounded-3xl border border-line bg-white p-8 text-center text-mute">
                Select a clause in the lease to see what it means.
              </div>
            )}
          </aside>
        </div>
      )}

      {view === "lease" && (
        <ClauseSheet
          clause={sheetOpen ? selected : null}
          onClose={() => setSheetOpen(false)}
          className="lg:hidden"
          position={
            selected && selectedIssue >= 0
              ? {
                index: selectedIssue,
                total: issues.length,
                onPrev: selectedIssue > 0 ? () => selectClause(issues[selectedIssue - 1]) : undefined,
                onNext: selectedIssue < issues.length - 1 ? () => selectClause(issues[selectedIssue + 1]) : undefined,
              }
              : undefined
          }
          reviewed={selected && selectedIssue >= 0 ? { value: selected.reviewed, onToggle: () => toggleReviewed(selected) } : undefined}
          email={selected && canEmail(selected) ? { added: emailIds.includes(selected.id), onToggle: () => toggleEmail(selected) } : undefined}
          onAsk={
            selected
              ? () => {
                setSheetOpen(false);
                askAbout(selected);
              }
              : undefined
          }
        />
      )}

      {view === "summary" && (
        <div className="fixed inset-x-0 bottom-0 z-40 flex gap-2 border-t border-line bg-white/95 px-4 pb-[max(0.75rem,env(safe-area-inset-bottom))] pt-3 backdrop-blur md:hidden">
          {isLatest && issues.length > 0 && (
            <button
              type="button"
              onClick={() => openEmail()}
              className="flex min-h-12 min-w-12 flex-1 cursor-pointer items-center justify-center gap-2 rounded-xl bg-brand-dark font-semibold text-white"
            >
              <Mail size={18} aria-hidden />
              Email landlord
              {emailIds.length > 0 && (
                <span className="grid min-w-5 place-items-center rounded-full bg-white px-1.5 text-xs text-brand-dark">{emailIds.length}</span>
              )}
            </button>
          )}
          <button
            type="button"
            onClick={() => setChatOpen(!chatOpen)}
            aria-expanded={chatOpen}
            className={cn(
              "flex min-h-12 cursor-pointer items-center justify-center gap-2 rounded-xl border px-4 font-semibold",
              chatOpen ? "border-brand bg-brand-soft text-brand-dark" : "border-line bg-white text-brand-dark",
              !(isLatest && issues.length > 0) && "flex-1",
            )}
          >
            <MessageCircleQuestion size={18} aria-hidden />
            Ask
          </button>
        </div>
      )}

      {allDone && !emailOpen && (
        <div role="status" className="fixed inset-x-4 bottom-24 z-[70] mx-auto max-w-sm animate-pop-in rounded-3xl bg-white p-5 text-center shadow-2xl ring-1 ring-line md:bottom-8">
          <span className="relative mx-auto grid size-14 place-items-center rounded-full bg-ok-bg text-ok">
            {[0, 45, 90, 135, 180, 225, 270, 315].map((angle) => (
              <span key={angle} aria-hidden className="animate-burst absolute size-1.5 rounded-full bg-[#2bb3a3]" style={{ "--angle": `${angle}deg` } as React.CSSProperties} />
            ))}
            <CircleCheck size={28} aria-hidden />
          </span>
          <p className="mt-3 font-display text-xl font-semibold text-brand-dark">All {issues.length} issues checked</p>
          <p className="mt-1 text-sm text-mute">Next: email your landlord about the clauses you want to be changed.</p>
          <div className="mt-4 flex justify-center gap-2">
            <button type="button" onClick={() => setAllDone(false)} className="min-h-11 cursor-pointer rounded-full px-4 text-sm font-semibold text-mute hover:bg-surface">
              Close
            </button>
            <button
              type="button"
              onClick={() => {
                setAllDone(false);
                setSheetOpen(false);
                openEmail();
              }}
              className="min-h-11 cursor-pointer rounded-full bg-brand px-5 text-sm font-semibold text-white hover:bg-brand-dark"
            >
              {emailIds.length > 0 ? `Open email (${emailIds.length})` : "Write the email"}
            </button>
          </div>
        </div>
      )}

      {emailToast > 0 && !emailOpen && (
        <div
          role="status"
          className="fixed inset-x-4 top-[4.75rem] z-[70] mx-auto flex max-w-md animate-pop-in items-center gap-3 rounded-2xl bg-brand-dark py-2 pl-4 pr-2 text-sm text-white shadow-xl md:bottom-6 md:top-auto lg:hidden"
        >
          <Check size={17} className="shrink-0" aria-hidden />
          <span className="min-w-0 flex-1">
            Added to email <b>({emailToast})</b>
          </span>
          <button
            type="button"
            onClick={() => {
              setEmailToast(0);
              setSheetOpen(false);
              openEmail();
            }}
            className="h-[45px] shrink-0 cursor-pointer rounded-xl bg-white px-4 font-semibold text-brand-dark transition hover:bg-brand-soft active:scale-95"
          >
            View email
          </button>
        </div>
      )}

      {emailOpen && (
        <LandlordEmailPanel
          analysis={{ ...analysis, clauses }}
          selectedIds={emailIds}
          onChangeSelected={setEmailIds}
          onClose={() => setEmailOpen(false)}
          onSent={markEmailSent}
        />
      )}

      {uploadOpen && (
        <UploadVersionDialog
          analysis={analysis}
          nextVersion={(latestVersion?.version ?? 1) + 1}
          onClose={() => setUploadOpen(false)}
        />
      )}

      <AskClauseGuard
        analysisId={analysis.id}
        open={chatOpen}
        reference={chatClause}
        onOpenChange={setChatOpen}
        onClearReference={() => setChatClause(null)}
        hideButtonOnMobile={view !== "changes"}
      />

    </div>
  );
}

function SummaryBar({
  counts,
  activeStatus,
  showJump,
  onJump,
  checked,
  total,
  onCheckNext,
}: {
  counts: Record<Clause["status"], number>;
  activeStatus: Clause["status"] | null;
  showJump: boolean;
  onJump: (status: Clause["status"]) => void;
  checked: number;
  total: number;
  onCheckNext: () => void;
}) {

  return (
    <section
      aria-label="Lease summary"
      className="max-md:hidden md:contents"
    >
      {showJump && (
        <div className="flex min-w-0 md:min-w-[30rem] md:flex-1">
          <div
            role="group"
            aria-label="Jump to clauses by rating"
            className="flex max-w-full gap-0.5 rounded-[1.6rem] border border-line bg-white p-1.5 shadow-soft md:w-full"
          >
            {STATUS_ORDER.map((s) => (
              <button
                key={s}
                type="button"
                onClick={() => onJump(s)}
                disabled={counts[s] === 0}
                title={counts[s] ? `Jump to the next “${STATUS[s].label.toLowerCase()}” clause` : undefined}
                aria-pressed={activeStatus === s}
                className={cn(
                  "inline-flex h-[45px] shrink-0 cursor-pointer font-semibold items-center justify-center gap-2 whitespace-nowrap rounded-full px-3.5 text-sm transition-all duration-200 disabled:cursor-default disabled:opacity-45 md:h-9 md:flex-1",
                  activeStatus === s
                    ? "bg-brand-dark text-white shadow-sm"
                    : "text-mute enabled:hover:bg-surface enabled:hover:text-ink",
                )}
              >
                <span className={cn("size-2 rounded-full", STATUS[s].solid, activeStatus === s && "ring-2 ring-white")} aria-hidden />
                <span className="font-semibold">{counts[s]}</span>
                {STATUS[s].label.toLowerCase()}
              </button>
            ))}
          </div>
        </div>
      )}

      {total > 0 && (
        <div
          data-tour="issues-checked"
          title="Flagged clauses you have marked as reviewed"
          className="ml-auto flex h-12 shrink-0 items-center gap-3 rounded-full border border-line bg-white pl-5 pr-0.5 shadow-soft"
        >
          <span className="text-sm text-mute max-lg:sr-only">Issues checked</span>
          <span className="h-1.5 w-16 overflow-hidden rounded-full bg-line">
            <span className="block h-full rounded-full bg-brand transition-[width] duration-700 ease-out motion-reduce:transition-none" style={{ width: `${(checked / total) * 100}%` }} />
          </span>
          <span className="whitespace-nowrap text-sm text-mute">
            <b className="font-semibold text-ink">{checked}</b> of {total}
          </span>
          {checked < total ? (
            <button
              type="button"
              onClick={onCheckNext}
              title="Check next issue"
              className="inline-flex h-9 cursor-pointer items-center justify-center gap-1.5 rounded-full bg-brand-dark px-4 text-sm font-semibold text-white transition hover:bg-brand active:scale-95 max-lg:w-11 max-lg:px-0"
            >
              <span className="max-lg:sr-only">Check next</span>
              <ArrowRight size={15} />
            </button>
          ) : (
            <span className="inline-flex items-center gap-1.5 pr-3 text-sm font-semibold text-ok">
              <CircleCheck size={16} />
              Done
            </span>
          )}
        </div>
      )}
    </section>
  );
}

function ViewSwitch({
  view,
  onChange,
  showChanges,
  showActions,
}: {
  view: WorkspaceView;
  onChange: (view: WorkspaceView) => void;
  showChanges: boolean;
  showActions: boolean;
}) {
  const options: { value: WorkspaceView; label: string; short: string; Icon: typeof List }[] = [
    { value: "summary", label: "Summary", short: "Summary", Icon: List },
    { value: "lease", label: "Lease viewer", short: "Lease", Icon: FileText },
    ...(showActions ? [{ value: "actions" as const, label: "Action list", short: "Actions", Icon: ListChecks }] : []),
    ...(showChanges ? [{ value: "changes" as const, label: "What changed", short: "Changes", Icon: GitCompare }] : []),
  ];
  const active = Math.max(0, options.findIndex((o) => o.value === view));
  return (
    <>
      <div role="radiogroup" aria-label="How to show the lease" data-tour="view-switch" className="relative grid auto-cols-fr grid-flow-col rounded-2xl border border-[#cfe1e2] bg-white p-1 shadow-soft md:hidden">
        <span
          aria-hidden
          className="absolute inset-y-1 left-1 rounded-xl bg-brand-dark shadow-sm transition-transform duration-300 ease-out motion-reduce:transition-none"
          style={{ width: `calc((100% - 0.5rem) / ${options.length})`, transform: `translateX(${active * 100}%)` }}
        />
        {options.map(({ value, short, Icon }) => (
          <button
            key={value}
            type="button"
            role="radio"
            aria-checked={view === value}
            onClick={() => onChange(value)}
            className={cn(
              "relative flex min-h-[54px] cursor-pointer flex-col items-center justify-center gap-1 rounded-xl px-1 text-xs font-semibold transition-colors duration-300 active:scale-95",
              view === value ? "text-white" : "text-ink/70",
            )}
          >
            <Icon size={19} aria-hidden />
            {short}
          </button>
        ))}
      </div>
      <div
        data-tour="view-switch"
        role="radiogroup"
        aria-label="How to show the lease"
        className={cn("max-md:hidden", "flex w-full shrink-0 items-center gap-1 self-start rounded-full border border-line bg-white p-1.5 shadow-soft md:inline-flex md:w-auto md:max-w-full")}
      >
        {options.map(({ value, label, Icon }) => (
          <button
            key={value}
            type="button"
            role="radio"
            aria-checked={view === value}
            onClick={() => onChange(value)}
            className={cn(
              "inline-flex h-[45px] flex-1 shrink-0 cursor-pointer items-center justify-center gap-1.5 whitespace-nowrap rounded-full px-3 text-sm font-semibold transition-colors sm:px-4 md:h-9 md:flex-none",
              view === value ? "bg-brand-dark text-white shadow-sm" : "text-brand-dark hover:bg-surface",
            )}
          >
            <Icon size={15} aria-hidden className={cn(options.length > 2 && "hidden sm:block")} />
            {label}
          </button>
        ))}
      </div>
    </>
  );
}

function LeaseClause({
  clause,
  index = 0,
  isSelected,
  onSelect,
}: {
  clause: Clause;
  index?: number;
  isSelected: boolean;
  onSelect: () => void;
}) {
  const style = STATUS[clause.status];


  return (
    <div
      id={`clause-${clause.id}`}
      style={{ animationDelay: `${Math.min(index, 8) * 60}ms` }}
      className={cn(
        "relative scroll-my-6",
      )}
    >
      <Tooltip text={`${style.label}: ${style.hint}`} side="right" className="absolute -left-8 top-1 sm:-left-10">
        <span className={cn("grid size-6 place-items-center rounded-full text-white", style.solid)}>
          <style.Icon size={14} aria-hidden />
        </span>
      </Tooltip>

      <button
        onClick={onSelect}
        aria-pressed={isSelected}
        aria-label={`Clause ${clause.number}, ${clause.title}: ${style.label}`}
        className={cn(
          "group -mx-2 block w-[calc(100%+1rem)] cursor-pointer rounded-md px-2 py-1 text-left transition-colors",
          isSelected ? "bg-brand-soft/70 outline-2 outline-brand" : "hover:bg-surface",
        )}
      >
        <span className="mb-1 flex items-center gap-2 font-bold">
          {clause.number}. {clause.title}
          {clause.reviewed && (
            <Tooltip text="You marked this clause as reviewed">
              <Check size={15} className="text-ok" aria-label="Reviewed" />
            </Tooltip>
          )}
        </span>
        <span className={cn("box-decoration-clone px-0.5", style.mark)}>{clause.text}</span>
      </button>
    </div>
  );
}


function ClausePanel({
  clause,
  issues,
  detailed,
  onSelect,
  onAsk,
  onToggleReviewed,
  inEmail,
  onToggleEmail,
  analysisId,
  startCorrection,
  onCorrected,
}: {
  clause: Clause;
  issues: Clause[];
  detailed: boolean;
  onSelect: (clause: Clause) => void;
  onAsk: () => void;
  onToggleReviewed: () => void;
  inEmail: boolean;
  onToggleEmail?: () => void;
  analysisId: string;
  startCorrection: boolean;
  onCorrected: (correction: TopicCorrection) => void;
}) {
  const style = STATUS[clause.status];
  const issueIndex = issues.findIndex((c) => c.id === clause.id);
  const previousIssue = issueIndex > 0 ? issues[issueIndex - 1] : null;
  const nextIssue = issueIndex === -1 ? issues[0] : issues[issueIndex + 1];

  const issueLabel = issueIndex === -1 ? `${issues.length} issues` : `Issue ${issueIndex + 1} of ${issues.length}`;

  return (
    <div className="flex max-h-full min-h-0 flex-col overflow-hidden rounded-3xl border border-line bg-white shadow-soft">
      <div className={cn("shrink-0 px-5 pb-3 pt-3", style.soft)}>
        <div className="flex items-center justify-between gap-2">
          <p className={cn("flex items-center gap-1.5 text-sm font-semibold", style.text)}>
            <style.Icon size={16} />
            {style.label}
          </p>
          {issues.length > 0 && (
            <div className="flex items-center gap-0.5" aria-label="Flagged clauses">
              <button
                type="button"
                onClick={() => previousIssue && onSelect(previousIssue)}
                disabled={!previousIssue}
                aria-label="Previous issue"
                title="Previous issue"
                className="grid size-[45px] cursor-pointer place-items-center rounded-full text-brand-dark hover:bg-white/70 disabled:cursor-not-allowed disabled:opacity-30 lg:size-8"
              >
                <ChevronLeft size={17} />
              </button>
              <span className="min-w-[5.5rem] text-center text-xs font-medium text-mute">{issueLabel}</span>
              <button
                type="button"
                onClick={() => nextIssue && onSelect(nextIssue)}
                disabled={!nextIssue}
                aria-label="Next issue"
                title="Next issue"
                className="grid size-[45px] cursor-pointer place-items-center rounded-full bg-brand text-white hover:bg-brand-dark disabled:cursor-not-allowed disabled:opacity-30 lg:size-8"
              >
                <ChevronRight size={17} />
              </button>
            </div>
          )}
        </div>
        <h2 className="mt-1 line-clamp-2 font-display text-lg font-semibold leading-snug text-brand-dark" title={clause.title}>
          {clause.number}. {clause.title}
        </h2>
        <p className="mt-0.5 text-xs font-medium text-mute">
          Clause {clause.number}, page {clause.page} of the lease
        </p>
        {clause.confidence !== "high" && (
          <p className="mt-0.5 text-xs text-mute">
            ClauseGuard is {clause.confidence === "medium" ? "fairly" : "not very"} confident about this result — double-check it.
          </p>
        )}
      </div>

      <div className="min-h-0 flex-1 space-y-5 overflow-auto px-5 py-4 text-[15px]">
        <blockquote className="border-l-2 border-line pl-4 font-serif italic text-mute lg:hidden">“{clause.text}”</blockquote>

        <div>
          <h3 className="text-sm font-semibold uppercase tracking-wide text-mute">What it means</h3>
          <p className="mt-1.5 leading-relaxed text-ink">{clause.explanation}</p>
        </div>

        {clause.reason && (
          <details open={detailed || clause.status === "red"} className="group rounded-2xl bg-brand-soft/70">
            <summary className="flex cursor-pointer list-none items-center gap-2 px-4 py-3 font-semibold text-brand-dark [&::-webkit-details-marker]:hidden">
              <ChevronDown size={18} className="shrink-0 -rotate-90 transition-transform group-open:rotate-0" />
              Why ClauseGuard flagged this
            </summary>
            <p className="px-4 pb-4 pl-10 leading-relaxed text-ink">{clause.reason}</p>
          </details>
        )}

        {clause.nextSteps.length > 0 && (
          <div>
            <h3 className="text-sm font-semibold uppercase tracking-wide text-mute">What you can do</h3>
            <ul className="mt-2 space-y-2">
              {clause.nextSteps.map((step) => (
                <li key={step} className="flex gap-2.5 rounded-xl bg-surface px-3 py-2.5 leading-relaxed text-ink">
                  <CircleCheck size={18} className="mt-0.5 shrink-0 text-brand" />
                  {step}
                </li>
              ))}
            </ul>
          </div>
        )}

        {clause.sources.length > 0 && (
          <div>
            <h3 className="flex items-center gap-2 text-sm font-semibold uppercase tracking-wide text-mute">
              <BookOpen size={15} />
              Sources
            </h3>
            <ul className="mt-2 space-y-2">
              {clause.sources.map((source, i) => (
                <li key={`${source.title}-${i}`} className="text-sm">
                  {source.url ? (
                    <a
                      href={source.url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-start gap-1.5 font-medium text-brand hover:underline"
                    >
                      {source.title}
                      <ExternalLink size={14} className="mt-0.5 shrink-0" />
                    </a>
                  ) : (
                    <span className="font-medium text-ink">{source.title}</span>
                  )}
                  {source.note && <span className="block text-mute">{source.note}</span>}
                </li>
              ))}
            </ul>
          </div>
        )}

        <TopicFeedback analysisId={analysisId} clause={clause} demo={isSampleId(analysisId)} startOpen={startCorrection} onSent={onCorrected} />
      </div>

      <div className="flex shrink-0 flex-wrap gap-2 border-t border-line bg-white px-4 pb-[max(0.75rem,env(safe-area-inset-bottom))] pt-3 lg:pb-3">
        {onToggleEmail && <AddToEmailButton added={inEmail} onToggle={onToggleEmail} fullWidth />}
        <button
          type="button"
          onClick={onAsk}
          className="flex min-h-12 flex-1 cursor-pointer items-center justify-center gap-2 rounded-xl bg-brand px-3 text-sm font-semibold text-white lg:min-h-10 transition-colors hover:bg-brand-dark focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand focus-visible:ring-offset-2"
        >
          <MessageCircleQuestion size={16} aria-hidden />Ask about this clause
        </button>
        <button
          type="button"
          onClick={onToggleReviewed}
          aria-pressed={clause.reviewed}
          className={cn(
            "flex min-h-12 cursor-pointer items-center justify-center gap-1.5 rounded-xl border px-3 text-sm font-semibold transition-colors lg:min-h-10",
            clause.reviewed ? "border-ok-line bg-ok-bg text-ok" : "border-line bg-white text-brand-dark hover:bg-surface",
          )}
        >
          <Check size={16} aria-hidden />
          {clause.reviewed ? "Reviewed" : "Mark reviewed"}
        </button>
      </div>
    </div>
  );
}


function IconButton({
  label,
  disabled,
  onClick,
  children,
}: {
  label: string;
  disabled: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <Tooltip text={label} side="bottom">
      <button
        aria-label={label}
        disabled={disabled}
        onClick={onClick}
        className="grid size-[45px] cursor-pointer place-items-center rounded-full text-brand-dark hover:bg-surface disabled:cursor-not-allowed disabled:opacity-30 md:size-9"
      >
        {children}
      </button>
    </Tooltip>
  );
}