import { useEffect, useId, useRef } from "react";
import { ShieldAlert, X } from "lucide-react";

interface ConfirmDialogProps {
  open: boolean;
  title: string;
  description: string;
  details?: string[];
  confirmLabel: string;
  busy?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}

export function ConfirmDialog({
  open,
  title,
  description,
  details = [],
  confirmLabel,
  busy = false,
  onConfirm,
  onCancel,
}: ConfirmDialogProps) {
  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const titleId = useId();

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;

    if (open && !dialog.open) {
      dialog.showModal();
    } else if (!open && dialog.open) {
      dialog.close();
    }
  }, [open]);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    const handleClose = () => {
      dialog.returnValue = "";
      if (open) onCancel();
    };
    dialog.addEventListener("close", handleClose);
    return () => dialog.removeEventListener("close", handleClose);
  }, [open, onCancel]);

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={titleId}
      className="w-full max-w-md rounded-xl border border-[#E2E8F0] bg-white p-0 text-[#10243A] shadow-xl"
    >
      <div className="flex items-center justify-between gap-3 border-b border-[#E2E8F0] px-5 py-4">
        <div className="flex items-center gap-2.5">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-teal-50 text-[#0D9488]">
            <ShieldAlert className="h-4 w-4" aria-hidden="true" />
          </span>
          <h1 id={titleId} className="text-base font-semibold text-[#10243A]">
            {title}
          </h1>
        </div>
        <button
          type="button"
          onClick={onCancel}
          disabled={busy}
          aria-label="Close confirmation dialog"
          className="rounded-lg p-1.5 text-[#64748B] hover:bg-slate-100 hover:text-[#10243A] disabled:opacity-50"
        >
          <X className="h-4 w-4" aria-hidden="true" />
        </button>
      </div>

      <div className="space-y-3 px-5 py-4 text-sm text-[#64748B]">
        <p className="text-[#10243A]">{description}</p>
        {details.length > 0 ? (
          <ul className="space-y-1.5 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3 text-xs text-[#10243A]">
            {details.map((line, i) => (
              <li key={i}>{line}</li>
            ))}
          </ul>
        ) : null}
        <p className="rounded-lg border border-teal-200 bg-teal-50/70 px-3 py-2 text-xs text-[#0F766E]">
          Simulated workflow only: approving records the decision in SQLite and updates simulated plant state without controlling physical machinery.
        </p>
      </div>

      <div className="flex items-center justify-end gap-2.5 border-t border-[#E2E8F0] bg-[#F8FAFC] px-5 py-3.5">
        <button
          type="button"
          autoFocus
          onClick={onCancel}
          disabled={busy}
          className="rounded-lg border border-[#E2E8F0] bg-white px-3.5 py-2 text-xs font-medium text-[#10243A] hover:bg-slate-50 disabled:opacity-50"
        >
          Cancel
        </button>
        <button
          type="button"
          onClick={onConfirm}
          disabled={busy}
          className="rounded-lg bg-[#0D9488] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#0F766E] disabled:opacity-50"
        >
          {busy ? "Approving..." : confirmLabel}
        </button>
      </div>
    </dialog>
  );
}
