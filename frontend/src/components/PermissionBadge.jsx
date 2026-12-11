const STYLES = {
  OWNER: "bg-indigo-50 text-indigo-700 border-indigo-200",
  DOWNLOAD: "bg-emerald-50 text-emerald-700 border-emerald-200",
  VIEW: "bg-amber-50 text-amber-700 border-amber-200",
  ADMIN: "bg-purple-50 text-purple-700 border-purple-200",
  USER: "bg-slate-100 text-slate-700 border-slate-200",
};

export function PermissionBadge({ level }) {
  const cls = STYLES[level] || "bg-slate-100 text-slate-700 border-slate-200";
  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold border ${cls}`}
    >
      {level}
    </span>
  );
}
