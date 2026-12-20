import type { ReactNode } from "react";
import type { FolderSummary } from "../api";
import { STATUS_LABEL } from "../api";

export function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <section className={`rounded-xl border border-ink-800 bg-ink-900 ${className}`}>{children}</section>;
}

export function Chip({ active, onClick, children }: { active: boolean; onClick: () => void; children: ReactNode }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`rounded-lg border px-3 py-2 text-sm font-semibold transition-colors ${
        active
          ? "border-volt-500 bg-volt-600/20 text-volt-300"
          : "border-ink-700 bg-ink-850 text-ink-300 hover:border-ink-500 hover:text-ink-100"
      }`}
    >
      {children}
    </button>
  );
}

export function Label({ children, hint }: { children: ReactNode; hint?: string }) {
  return (
    <div className="mb-2">
      <div className="text-sm font-semibold">{children}</div>
      {hint && <div className="text-xs text-ink-500">{hint}</div>}
    </div>
  );
}

export const inputCls =
  "w-full rounded-lg border border-ink-700 bg-ink-850 px-3 py-2.5 text-sm outline-none placeholder:text-ink-500 focus:border-volt-500";

export function Button({
  children,
  onClick,
  disabled,
  variant = "primary",
  type = "button",
}: {
  children: ReactNode;
  onClick?: () => void;
  disabled?: boolean;
  variant?: "primary" | "ghost" | "danger";
  type?: "button" | "submit";
}) {
  const styles = {
    primary: "bg-volt-600 text-white hover:bg-volt-500",
    ghost: "border border-ink-700 bg-ink-850 hover:border-volt-500",
    danger: "border border-rose-500/40 bg-rose-500/10 text-rose-300 hover:bg-rose-500/20",
  }[variant];
  return (
    <button
      type={type}
      onClick={onClick}
      disabled={disabled}
      className={`inline-flex items-center justify-center gap-2 rounded-lg px-4 py-2.5 text-sm font-semibold transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${styles}`}
    >
      {children}
    </button>
  );
}

export function StatusBadge({ status }: { status: FolderSummary["status"] }) {
  const color = {
    draft: "bg-ink-700 text-ink-300",
    uploaded: "bg-sky-500/15 text-sky-300",
    queued: "bg-amber-500/15 text-amber-300",
    processing: "bg-volt-600/20 text-volt-300",
    ready: "bg-emerald-500/15 text-emerald-300",
    qc_failed: "bg-rose-500/15 text-rose-300",
    error: "bg-rose-500/15 text-rose-300",
  }[status];
  return <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${color}`}>{STATUS_LABEL[status]}</span>;
}

export function ProgressBar({ value }: { value: number }) {
  return (
    <div className="h-2 overflow-hidden rounded-full bg-ink-800">
      <div
        className="h-full rounded-full bg-gradient-to-r from-volt-700 to-volt-400 transition-[width] duration-500"
        style={{ width: `${Math.round(value * 100)}%` }}
      />
    </div>
  );
}

export function folderLabel(n: number) {
  return `DOSSIER ${String(n).padStart(2, "0")}`;
}
