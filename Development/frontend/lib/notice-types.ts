export type Status = "red" | "amber" | "green" | "grey";

export type StatusCounts = Record<Status, number>;

export type Confidence = "high" | "medium" | "low";

export type Source = {
  kind: string;
  title: string;
  url?: string | null;
  note?: string | null;
};

export type Clause = {
  id: string;
  number: string;
  title: string;
  text: string;
  page: number;
  status: Status;
  confidence: Confidence;
  explanation: string;
  reason: string;
  nextSteps: string[];
  sources: Source[];
  reviewed: boolean;
  topic?: string | null;
  correction?: TopicCorrection | null;
};

export type CorrectionStatus = "pending" | "approved" | "rejected";

export type RiskLevel = "high" | "medium" | "low" | "info";

export type TopicCorrection = {
  id: string;
  topic: string | null;
  suggestedRisk?: RiskLevel | null;
  note?: string | null;
  status: CorrectionStatus;
  createdAt: string;
};

export type AnalysisSummary = {
  id: string;
  fileName: string;
  createdAt: string;
  propertyAddress: string | null;
  counts: StatusCounts;
  version?: number;
  versionCount?: number;
};

export type AnalysisVersion = {
  id: string;
  version: number;
  createdAt: string;
  counts: StatusCounts;
};

export type Analysis = AnalysisSummary & {
  monthlyRentCents: number | null;
  depositCents: number | null;
  tenancyStart: string | null;
  // Missing for leases checked before the end date was stored: use leaseEndDate().
  tenancyEnd?: string | null;
  termMonths: number | null;
  pageCount: number;
  clauses: Clause[];
  versions?: AnalysisVersion[];
  actionList?: ActionList | null;
  topActions?: TopAction[] | null;
};

export type ActionGroup =
  | "tenant_must"
  | "not_allowed"
  | "charges"
  | "landlord_must"
  | "landlord_may"
  | "tenant_may"
  | "ending_lease"
  | "unpaid_rent";

export type ActionItem = {
  clause: string | number;
  quote: string;
};

export type ActionList = Partial<Record<ActionGroup, ActionItem[]>>;

export type TopAction = ActionItem & { group: ActionGroup };

export type LandlordEmailDraft = {
  subject: string;
  body: string;
};

export type UploadLeaseResponse = {
  id: string;
  message: string;
  fileName: string;
  fileSizeBytes: number;
  status: string;
  s3Key?: string | null;
  charCount?: number | null;
  counts?: StatusCounts | null;
};

export type ChatMessage = {
  role: "user" | "assistant";
  text: string;
};

export type NoticeType = "termination" | "rent" | "entry" | "other";

export type NoticeVerdict = "valid" | "attention" | "invalid" | "info";

export type NoticeCheck = {
  status: "pass" | "warn" | "fail" | "info";
  title: string;
  detail: string;
  source?: string | null;
};

export type NoticeSummary = {
  id: string;
  type: NoticeType;
  verdict: NoticeVerdict;
  summary: string;
  createdAt: string;
};

export type Notice = NoticeSummary & {
  checks: NoticeCheck[];
  keyDates: { label: string; date: string }[];
  nextSteps: string[];
};

export type NoticeAnswers = Record<string, string | number | boolean>;

export type NoticeInput = {
  type: NoticeType;
  answers: NoticeAnswers;
};

export type EventKind = "event" | "deadline" | "rent";

export type EventSource = "user" | "lease" | "notice";

export type TimelineEvent = {
  id: string;
  title: string;
  date: string;
  kind: EventKind;
  note: string;
  done: boolean;
  source?: EventSource;
};

export type NewTimelineEvent = Pick<TimelineEvent, "title" | "date" | "kind" | "note">;

export type Preferences = {
  explanationDetail: "simple" | "detailed";
  remindersEnabled: boolean;
};

export type UserProfile = {
  id: string;
  firebaseUid: string;
  email: string;
  displayName: string | null;
  phoneNumber: string | null;
  role: string;
  isActive: boolean;
  createdAt: string;
};

export type GdprExport = {
  user: Record<string, unknown>;
  exportedAt: string;
};
export type ReviewCorrection = {
  id: string;
  clauseText: string;
  modelTopic: string;
  userTopic: string | null;
  modelRisk?: RiskLevel | null;
  suggestedRisk?: RiskLevel | null;
  note?: string | null;
  status: CorrectionStatus;
  createdAt: string;
};

export type ModelSummary = {
  version: string;
  macroF1: number;
  liveSince: string;
  approvedSinceRetrain: number;
  waiting: number;
};

export type RetrainStep = "adding" | "training" | "testing" | "comparing";

export type RetrainRun = {
  id: string;
  status: "running" | "finished" | "failed";
  step: RetrainStep;
  startedAt: string;
  fromVersion: string;
  toVersion: string;
  correctionsAdded: number;
  oldScore: number;
  newScore?: number | null;
  deployed?: boolean | null;
  leasesTested?: number | null;
  leasesTotal?: number | null;
  error?: string | null;
};

export type ModelVersion = {
  version: string;
  createdAt: string;
  correctionsAdded: number;
  macroF1?: number | null;
  result: "live" | "draft" | "kept" | "replaced" | "running" | "failed";
};
