import { AlertTriangle, CheckCircle2, Info } from "lucide-react";

const VARIANTS = {
  error: {
    box: "bg-rose-50 border-rose-200 text-rose-800",
    Icon: AlertTriangle,
  },
  success: {
    box: "bg-emerald-50 border-emerald-200 text-emerald-800",
    Icon: CheckCircle2,
  },
  info: {
    box: "bg-sky-50 border-sky-200 text-sky-800",
    Icon: Info,
  },
};

export function Alert({ type = "info", message, onDismiss }) {
  if (!message) return null;
  const { box, Icon } = VARIANTS[type] || VARIANTS.info;
  return (
    <div className={`flex items-start justify-between gap-3 rounded-lg border px-4 py-3 text-sm ${box}`}>
      <div className="flex items-start gap-2.5">
        <Icon className="h-4 w-4 mt-0.5 shrink-0" />
        <span>{message}</span>
      </div>
      {onDismiss && (
        <button
          type="button"
          onClick={onDismiss}
          className="text-xs font-medium opacity-70 hover:opacity-100"
        >
          Dismiss
        </button>
      )}
    </div>
  );
}
