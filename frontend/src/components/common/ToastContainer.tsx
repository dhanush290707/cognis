import { AlertCircle, CheckCircle2, Info, X } from "lucide-react";
import type { ToastMessage } from "../../types";

interface ToastContainerProps {
  toasts: ToastMessage[];
  onDismiss: (id: string) => void;
}

const TONE_STYLES: Record<ToastMessage["tone"], string> = {
  info: "border-[#E2E8F0] bg-white text-[#10243A]",
  success: "border-emerald-200 bg-white text-emerald-900",
  warning: "border-amber-200 bg-white text-amber-900",
  error: "border-red-200 bg-white text-red-900",
};

const ICON_COLORS: Record<ToastMessage["tone"], string> = {
  info: "text-[#0D9488]",
  success: "text-emerald-600",
  warning: "text-amber-600",
  error: "text-red-600",
};

export function ToastContainer({ toasts, onDismiss }: ToastContainerProps) {
  if (toasts.length === 0) return null;

  return (
    <div
      aria-live="polite"
      className="fixed right-4 bottom-4 z-50 flex w-full max-w-sm flex-col gap-2"
    >
      {toasts.map((toast) => {
        const Icon =
          toast.tone === "success"
            ? CheckCircle2
            : toast.tone === "error" || toast.tone === "warning"
              ? AlertCircle
              : Info;

        return (
          <div
            key={toast.id}
            className={`flex items-start gap-3 rounded-xl border p-3.5 shadow-lg ${TONE_STYLES[toast.tone]}`}
          >
            <Icon
              className={`mt-0.5 h-4 w-4 shrink-0 ${ICON_COLORS[toast.tone]}`}
              aria-hidden="true"
            />
            <div className="min-w-0 flex-1">
              <p className="text-xs font-semibold text-[#10243A]">
                {toast.title}
              </p>
              {toast.description ? (
                <p className="mt-0.5 text-xs text-[#64748B]">
                  {toast.description}
                </p>
              ) : null}
            </div>
            <button
              type="button"
              onClick={() => onDismiss(toast.id)}
              aria-label={`Dismiss notification: ${toast.title}`}
              className="rounded-md p-1 text-[#64748B] hover:bg-slate-100 hover:text-[#10243A]"
            >
              <X className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          </div>
        );
      })}
    </div>
  );
}
