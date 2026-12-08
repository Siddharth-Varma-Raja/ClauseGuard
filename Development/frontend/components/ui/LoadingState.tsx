import { Loader2 } from "lucide-react";

type LoadingStateProps = {
  label?: string;
};

export default function LoadingState({ label = "Loading…" }: LoadingStateProps) {
  return (
    <div role="status" className="mx-auto w-full max-w-[1240px] space-y-4 py-2">
      <span className="sr-only">{label}</span>
      <div aria-hidden className="skeleton h-9 w-2/3 max-w-md rounded-xl" />
      <div aria-hidden className="skeleton h-4 w-1/2 max-w-sm rounded-lg" />
      <div aria-hidden className="skeleton h-40 rounded-3xl sm:h-48" />
      <div aria-hidden className="grid gap-4 sm:grid-cols-2">
        <div className="skeleton h-28 rounded-3xl" />
        <div className="skeleton h-28 rounded-3xl" />
      </div>
    </div>
  );
}