import type { RiskLevel, Status } from "./notice-types";

export const RISKS: { value: RiskLevel; label: string }[] = [
  { value: "high", label: "High" },
  { value: "medium", label: "Medium" },
  { value: "low", label: "Low" },
  { value: "info", label: "Info only" },
];

const FROM_STATUS: Record<Status, RiskLevel> = { red: "high", amber: "medium", green: "low", grey: "info" };

export const RISK_TONE: Record<RiskLevel, string> = {
  high: "bg-bad-bg text-bad ring-bad-line",
  medium: "bg-warn-bg text-warn ring-warn-line",
  low: "bg-ok-bg text-ok ring-ok-line",
  info: "bg-neu-bg text-neu ring-neu-line",
};

export function statusRisk(status: Status) {
  return FROM_STATUS[status];
}

export function riskLabel(value: RiskLevel | null | undefined) {
  if (!value) return "";
  return RISKS.find((r) => r.value === value)?.label ?? value;
}

export function riskTag(value: RiskLevel | null | undefined) {
  if (!value) return "";
  return value === "info" ? riskLabel(value) : `${riskLabel(value)} risk`;
}
