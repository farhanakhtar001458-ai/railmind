"use client";

import React, { useEffect, useRef } from "react";
import { AlertTriangle, Loader2, RefreshCw, Inbox } from "lucide-react";

type KpiTone = "default" | "green" | "amber" | "red" | "cyan";

const KPI_ICON_TONE: Record<KpiTone, string> = {
  default: "text-[#9aa7b8]",
  green: "text-[#4ade80]",
  amber: "text-[#fbbf24]",
  red: "text-[#f87171]",
  cyan: "text-[#7dd3fc]",
};

const KPI_VALUE_TONE: Record<KpiTone, string> = {
  default: "text-[#e6edf3]",
  green: "text-[#4ade80]",
  amber: "text-[#fbbf24]",
  red: "text-[#f87171]",
  cyan: "text-[#7dd3fc]",
};

export function KpiCard({
  label,
  value,
  sublabel,
  icon: Icon,
  tone = "default",
}: {
  label: string;
  value: string | number;
  sublabel?: string;
  icon: React.ComponentType<{ className?: string; "aria-hidden"?: boolean }>;
  tone?: KpiTone;
}) {
  return (
    <div className="flex flex-col justify-between rounded-md border border-[#252c38] bg-[#141922] px-3.5 py-3">
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] font-semibold tracking-wider text-[#9aa7b8] uppercase">
          {label}
        </span>
        <Icon className={`h-4 w-4 shrink-0 ${KPI_ICON_TONE[tone]}`} aria-hidden={true} />
      </div>
      <div className={`mt-1.5 font-mono text-2xl font-semibold tabular-nums ${KPI_VALUE_TONE[tone]}`}>
        {value}
      </div>
      {sublabel ? (
        <div className="mt-1 text-xs text-[#9aa7b8]">{sublabel}</div>
      ) : null}
    </div>
  );
}

export function Panel({
  title,
  subtitle,
  actions,
  children,
  deferred = false,
  className = "",
  bodyClassName = "p-4",
  headingLevel = "h2",
}: {
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
  children: React.ReactNode;
  deferred?: boolean;
  className?: string;
  bodyClassName?: string;
  headingLevel?: "h2" | "h3";
}) {
  const Heading = headingLevel;
  return (
    <section
      className={`rounded-md border border-[#252c38] bg-[#141922] ${deferred ? "heavy-panel-deferred" : ""} ${className}`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#252c38] px-4 py-2.5">
        <div className="min-w-0">
          <Heading className="text-sm font-semibold tracking-tight text-[#e6edf3]">
            {title}
          </Heading>
          {subtitle ? (
            <p className="mt-0.5 text-xs text-[#9aa7b8]">{subtitle}</p>
          ) : null}
        </div>
        {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
      </div>
      <div className={bodyClassName}>{children}</div>
    </section>
  );
}

export function ScrollTableWrap({
  label,
  children,
  className = "",
}: {
  label: string;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      role="region"
      aria-label={label}
      tabIndex={0}
      className={`overflow-x-auto rounded border border-[#252c38] focus-visible:outline-2 focus-visible:outline-[#38bdf8] ${className}`}
    >
      {children}
    </div>
  );
}

export function StateNotice({
  kind,
  title,
  message,
  onRetry,
}: {
  kind: "loading" | "empty" | "error";
  title: string;
  message?: string;
  onRetry?: () => void;
}) {
  if (kind === "loading") {
    return (
      <div
        role="status"
        className="flex flex-col items-center justify-center rounded-md border border-[#252c38] bg-[#141922] px-6 py-10 text-center"
      >
        <Loader2 className="h-6 w-6 animate-spin text-[#38bdf8]" aria-hidden={true} />
        <p className="mt-3 text-sm font-medium text-[#e6edf3]">{title}</p>
        {message ? <p className="mt-1 text-xs text-[#9aa7b8]">{message}</p> : null}
      </div>
    );
  }

  if (kind === "error") {
    return (
      <div
        role="alert"
        className="flex flex-col items-start justify-between gap-3 rounded-md border border-[#612329] bg-[#2f1417] px-4 py-3.5 sm:flex-row sm:items-center"
      >
        <div className="flex items-start gap-2.5">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#f87171]" aria-hidden={true} />
          <div>
            <p className="text-sm font-semibold text-[#fecaca]">{title}</p>
            {message ? <p className="mt-0.5 text-xs text-[#fca5a5]">{message}</p> : null}
          </div>
        </div>
        {onRetry ? (
          <button
            type="button"
            onClick={onRetry}
            className="inline-flex shrink-0 items-center gap-1.5 rounded border border-[#7f2d34] bg-[#1b222e] px-3 py-1.5 text-xs font-semibold text-[#e6edf3] hover:bg-[#273142]"
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden={true} />
            Retry
          </button>
        ) : null}
      </div>
    );
  }

  return (
    <div className="flex flex-col items-center justify-center rounded-md border border-dashed border-[#303949] bg-[#11161f] px-6 py-8 text-center">
      <Inbox className="h-5 w-5 text-[#7d899b]" aria-hidden={true} />
      <p className="mt-2 text-sm font-medium text-[#cbd5e1]">{title}</p>
      {message ? <p className="mt-1 max-w-md text-xs text-[#9aa7b8]">{message}</p> : null}
    </div>
  );
}

export function ConfirmDialog({
  open,
  title,
  description,
  confirmLabel = "Confirm",
  confirmTone = "danger",
  onConfirm,
  onCancel,
}: {
  open: boolean;
  title: string;
  description: string;
  confirmLabel?: string;
  confirmTone?: "danger" | "primary";
  onConfirm: () => void;
  onCancel: () => void;
}) {
  const ref = useRef<HTMLDialogElement | null>(null);
  const titleId = "rm-confirm-dialog-title";

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) {
      dialog.showModal();
    } else if (!open && dialog.open) {
      dialog.close();
    }
  }, [open]);

  const handleClose = () => {
    const dialog = ref.current;
    if (!dialog) return;
    const val = dialog.returnValue;
    dialog.returnValue = "";
    if (val === "confirm") {
      onConfirm();
    } else {
      onCancel();
    }
  };

  return (
    <dialog
      ref={ref}
      className="rm-dialog"
      aria-labelledby={titleId}
      onClose={handleClose}
      onCancel={(e) => {
        e.preventDefault();
        onCancel();
      }}
    >
      <div className="p-5">
        <h1 id={titleId} className="text-base font-semibold text-[#e6edf3]">
          {title}
        </h1>
        <p className="mt-2 text-sm text-[#9aa7b8]">{description}</p>
        <form method="dialog" className="mt-5 flex justify-end gap-2">
          <button
            type="submit"
            value="cancel"
            autoFocus
            className="rounded border border-[#3d4859] bg-[#1b222e] px-3.5 py-1.5 text-xs font-semibold text-[#e6edf3] hover:bg-[#252e3e]"
          >
            Cancel
          </button>
          <button
            type="submit"
            value="confirm"
            className={`rounded border px-3.5 py-1.5 text-xs font-semibold ${
              confirmTone === "danger"
                ? "border-[#7f2d34] bg-[#7f1d1d] text-[#fef2f2] hover:bg-[#991b1b]"
                : "border-[#1f4868] bg-[#0284c7] text-white hover:bg-[#0369a1]"
            }`}
          >
            {confirmLabel}
          </button>
        </form>
      </div>
    </dialog>
  );
}

export function PageHeader({
  title,
  subtitle,
  actions,
}: {
  title: string;
  subtitle: string;
  actions?: React.ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3 border-b border-[#252c38] pb-3">
      <div>
        <h1
          id="main-heading"
          tabIndex={-1}
          className="text-xl font-semibold tracking-tight text-[#e6edf3] outline-none"
        >
          {title}
        </h1>
        <p className="mt-0.5 text-xs text-[#9aa7b8]">{subtitle}</p>
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
    </div>
  );
}
