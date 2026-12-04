import { AlertCircle, CheckCircle2, X } from "lucide-react";

interface AlertBannerProps {
  type: "error" | "success";
  message: string;
  onDismiss?: () => void;
}

export function AlertBanner({ type, message, onDismiss }: AlertBannerProps) {
  const isError = type === "error";
  return (
    <div
      role="alert"
      className={`flex items-start justify-between gap-3 rounded-xl px-4 py-3 text-sm border ${
        isError
          ? "bg-rose-500/10 border-rose-500/35 text-rose-200"
          : "bg-emerald-500/10 border-emerald-500/35 text-emerald-200"
      }`}
    >
      <div className="flex items-start gap-2.5">
        {isError ? (
          <AlertCircle className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
        ) : (
          <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
        )}
        <span>{message}</span>
      </div>
      {onDismiss && (
        <button
          type="button"
          onClick={onDismiss}
          className="text-slate-400 hover:text-white transition-colors"
          aria-label="Dismiss message"
        >
          <X className="w-4 h-4" />
        </button>
      )}
    </div>
  );
}
