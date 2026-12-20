import { useEffect, type ReactNode } from "react";
import { X } from "lucide-react";
import type { FolderSummary, LibStatus, PubStatus } from "../api";
import { LIB_STATUS_LABEL, PUB_STATUS_LABEL, STATUS_LABEL } from "../api";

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
  small = false,
  title,
}: {
  children: ReactNode;
  onClick?: () => void;
  disabled?: boolean;
  variant?: "primary" | "ghost" | "danger";
  type?: "button" | "submit";
  small?: boolean;
  title?: string;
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
      title={title}
      className={`inline-flex items-center justify-center gap-2 rounded-lg ${small ? "px-2.5 py-1.5 text-xs" : "px-4 py-2.5 text-sm"} font-semibold transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${styles}`}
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

const LIB_COLOR: Record<LibStatus, string> = {
  processing: "bg-volt-600/20 text-volt-300",
  ready: "bg-sky-500/15 text-sky-300",
  scheduled: "bg-amber-500/15 text-amber-300",
  publishing: "bg-fuchsia-500/15 text-fuchsia-300",
  published: "bg-emerald-500/15 text-emerald-300",
  failed: "bg-rose-500/15 text-rose-300",
};

export function LibStatusBadge({ status }: { status: LibStatus }) {
  return (
    <span className={`whitespace-nowrap rounded-full px-2 py-0.5 text-[11px] font-semibold ${LIB_COLOR[status]}`}>
      {LIB_STATUS_LABEL[status]}
    </span>
  );
}

const PUB_COLOR: Record<PubStatus, string> = {
  scheduled: LIB_COLOR.scheduled,
  publishing: LIB_COLOR.publishing,
  processing: LIB_COLOR.publishing,
  published: LIB_COLOR.published,
  inbox: "bg-teal-500/15 text-teal-300",
  failed: LIB_COLOR.failed,
  canceled: "bg-ink-700 text-ink-300",
};

export function PubStatusBadge({ status }: { status: PubStatus }) {
  return (
    <span className={`whitespace-nowrap rounded-full px-2 py-0.5 text-[11px] font-semibold ${PUB_COLOR[status]}`}>
      {PUB_STATUS_LABEL[status]}
    </span>
  );
}

export function Modal({
  title,
  onClose,
  children,
  wide = false,
}: {
  title: ReactNode;
  onClose: () => void;
  children: ReactNode;
  wide?: boolean;
}) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/75 p-4 backdrop-blur-sm sm:items-center" onMouseDown={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        className={`animate-rise my-4 w-full ${wide ? "max-w-3xl" : "max-w-lg"} rounded-xl border border-ink-700 bg-ink-900 shadow-2xl`}
        onMouseDown={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between gap-3 border-b border-ink-800 px-5 py-3.5">
          <h2 className="min-w-0 truncate font-bold">{title}</h2>
          <button onClick={onClose} aria-label="Fermer"><X className="size-5 text-ink-300" /></button>
        </div>
        <div className="p-5">{children}</div>
      </div>
    </div>
  );
}

export function Toggle({
  checked,
  onChange,
  label,
  hint,
  disabled,
}: {
  checked: boolean;
  onChange: (v: boolean) => void;
  label: ReactNode;
  hint?: ReactNode;
  disabled?: boolean;
}) {
  return (
    <label className={`flex items-start gap-3 ${disabled ? "cursor-not-allowed opacity-50" : "cursor-pointer"}`}>
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        disabled={disabled}
        onClick={() => onChange(!checked)}
        className={`mt-0.5 h-5 w-9 shrink-0 rounded-full p-0.5 transition-colors ${checked ? "bg-volt-600" : "bg-ink-700"}`}
      >
        <span className={`block size-4 rounded-full bg-white transition-transform ${checked ? "translate-x-4" : ""}`} />
      </button>
      <span className="min-w-0">
        <span className="block text-sm font-medium">{label}</span>
        {hint && <span className="block text-xs text-ink-500">{hint}</span>}
      </span>
    </label>
  );
}

export function Alert({ kind = "error", children }: { kind?: "error" | "warn" | "ok" | "info"; children: ReactNode }) {
  const c = {
    error: "border-rose-500/30 bg-rose-500/10 text-rose-200",
    warn: "border-amber-500/30 bg-amber-500/10 text-amber-100",
    ok: "border-emerald-500/30 bg-emerald-500/10 text-emerald-200",
    info: "border-volt-500/30 bg-volt-600/10 text-volt-100",
  }[kind];
  return <div className={`rounded-lg border p-3 text-sm ${c}`}>{children}</div>;
}

export function PageTitle({ title, subtitle, children }: { title: string; subtitle?: ReactNode; children?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-2xl font-extrabold tracking-tight">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-ink-500">{subtitle}</p>}
      </div>
      {children && <div className="flex flex-wrap gap-2">{children}</div>}
    </div>
  );
}
