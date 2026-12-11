import { Lock, RefreshCw } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import api, { getErrorMessage } from "../api/client";
import { Alert } from "../components/Alert";
import { useAuth } from "../context/AuthContext";
import { formatUtcDate } from "../utils/format";

const ACTIONS = [
  "",
  "LOGIN_SUCCESS",
  "DOCUMENT_UPLOAD",
  "DOCUMENT_SHARE",
  "PERMISSION_CHANGE",
  "DOCUMENT_REVOKE",
  "DOCUMENT_VIEW",
  "DOCUMENT_DOWNLOAD",
  "DOCUMENT_DELETE",
];

export function AuditLogsPage() {
  const { user } = useAuth();
  const [logs, setLogs] = useState([]);
  const [actionFilter, setActionFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadLogs = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const params = actionFilter ? `?action=${encodeURIComponent(actionFilter)}` : "";
      const resp = await api.get(`/audit-logs${params}`);
      setLogs(resp.data.audit_logs || []);
    } catch (err) {
      setError(getErrorMessage(err, "Failed to load audit logs."));
    } finally {
      setLoading(false);
    }
  }, [actionFilter]);

  useEffect(() => {
    loadLogs();
  }, [loadLogs]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-2xl font-bold text-slate-900">Audit Logs</h1>
            <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 border border-slate-200 px-2.5 py-0.5 text-xs font-medium text-slate-700">
              <Lock className="h-3 w-3" />
              Read-Only &bull; SHA-256 Chained
            </span>
          </div>
          <p className="mt-1 text-sm text-slate-500">
            {user?.role === "ADMIN"
              ? "Showing tamper-evident audit events across the entire application."
              : "Showing tamper-evident audit events for documents you own."}
          </p>
        </div>

        <div className="flex items-center gap-3">
          <select
            value={actionFilter}
            onChange={(e) => setActionFilter(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-700"
          >
            {ACTIONS.map((act) => (
              <option key={act || "ALL"} value={act}>
                {act || "All Event Types"}
              </option>
            ))}
          </select>

          <button
            type="button"
            onClick={loadLogs}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className="h-4 w-4" />
            Refresh
          </button>
        </div>
      </div>

      <Alert type="error" message={error} onDismiss={() => setError("")} />

      {loading ? (
        <div className="rounded-xl border border-slate-200 bg-white p-10 text-center text-sm text-slate-500">
          Loading audit chain...
        </div>
      ) : logs.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-10 text-center text-sm text-slate-500">
          No audit events recorded for this scope yet.
        </div>
      ) : (
        <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
          <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
            <thead className="bg-slate-50 font-semibold uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-4 py-3">Seq</th>
                <th className="px-4 py-3">Timestamp (UTC)</th>
                <th className="px-4 py-3">Action</th>
                <th className="px-4 py-3">Actor</th>
                <th className="px-4 py-3">Document ID</th>
                <th className="px-4 py-3">Metadata</th>
                <th className="px-4 py-3">Chain Hash (SHA-256)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {logs.map((entry) => (
                <tr key={entry.id} className="hover:bg-slate-50/70">
                  <td className="px-4 py-3 font-mono font-semibold text-slate-700">
                    #{entry.seq}
                  </td>
                  <td className="px-4 py-3 text-slate-600 whitespace-nowrap">
                    {formatUtcDate(entry.created_at)}
                  </td>
                  <td className="px-4 py-3">
                    <span className="inline-flex rounded-md bg-indigo-50 border border-indigo-200 px-2 py-0.5 font-semibold text-indigo-700">
                      {entry.action}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-slate-700">
                    {entry.actor_username || entry.actor_id || "—"}
                  </td>
                  <td className="px-4 py-3 font-mono text-slate-500">
                    {entry.document_id ? `${entry.document_id.slice(0, 8)}…` : "—"}
                  </td>
                  <td className="px-4 py-3 max-w-xs truncate font-mono text-slate-600">
                    {JSON.stringify(entry.metadata)}
                  </td>
                  <td className="px-4 py-3 font-mono text-slate-500" title={entry.current_hash}>
                    {entry.current_hash.slice(0, 14)}…
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
