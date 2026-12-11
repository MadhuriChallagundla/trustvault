import {
  Activity,
  AlertOctagon,
  CheckCircle2,
  FileText,
  RefreshCw,
  Share2,
  ShieldCheck,
  Users,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import api, { getErrorMessage } from "../api/client";
import { Alert } from "../components/Alert";
import { PermissionBadge } from "../components/PermissionBadge";
import { formatBytes, formatUtcDate } from "../utils/format";

export function AdminDashboardPage() {
  const [overview, setOverview] = useState(null);
  const [users, setUsers] = useState([]);
  const [documents, setDocuments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [verifying, setVerifying] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [ovResp, usersResp, docsResp] = await Promise.all([
        api.get("/admin/overview"),
        api.get("/admin/users"),
        api.get("/admin/documents"),
      ]);
      setOverview(ovResp.data);
      setUsers(usersResp.data.users || []);
      setDocuments(docsResp.data.documents || []);
    } catch (err) {
      setError(getErrorMessage(err, "Failed to load admin console."));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleVerifyChain = async () => {
    setVerifying(true);
    setError("");
    setSuccess("");
    try {
      const resp = await api.get("/audit-logs/verify");
      setOverview((prev) => (prev ? { ...prev, audit_integrity: resp.data } : prev));
      setSuccess(
        resp.data.valid
          ? `Audit chain verified (${resp.data.total_events} events intact).`
          : "Audit chain verification detected integrity errors!"
      );
    } catch (err) {
      setError(getErrorMessage(err, "Verification failed."));
    } finally {
      setVerifying(false);
    }
  };

  const handleToggleUser = async (target) => {
    setError("");
    setSuccess("");
    try {
      await api.patch(`/admin/users/${target.id}/status`, {
        is_active: !target.is_active,
      });
      setSuccess(
        `${target.username} is now ${!target.is_active ? "active" : "disabled"}.`
      );
      await loadAll();
    } catch (err) {
      setError(getErrorMessage(err, "Failed to update user status."));
    }
  };

  if (loading) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-10 text-center text-sm text-slate-500">
        Loading administrator telemetry...
      </div>
    );
  }

  const integrity = overview?.audit_integrity;
  const stats = overview?.stats || {};

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Administrator Console</h1>
          <p className="mt-1 text-sm text-slate-500">
            Platform-wide security oversight, audit integrity verification, and user status control.
          </p>
        </div>
        <button
          type="button"
          onClick={handleVerifyChain}
          disabled={verifying}
          className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 px-4 py-2.5 text-sm font-semibold text-white transition disabled:opacity-50"
        >
          <RefreshCw className={`h-4 w-4 ${verifying ? "animate-spin" : ""}`} />
          {verifying ? "Verifying Chain..." : "Verify Audit Hash Chain"}
        </button>
      </div>

      <Alert type="error" message={error} onDismiss={() => setError("")} />
      <Alert type="success" message={success} onDismiss={() => setSuccess("")} />

      {integrity && (
        <div
          className={`rounded-xl border p-5 flex flex-wrap items-center justify-between gap-4 ${
            integrity.valid
              ? "border-emerald-200 bg-emerald-50 text-emerald-900"
              : "border-rose-300 bg-rose-50 text-rose-900"
          }`}
        >
          <div className="flex items-start gap-3">
            {integrity.valid ? (
              <CheckCircle2 className="h-6 w-6 text-emerald-600 shrink-0 mt-0.5" />
            ) : (
              <AlertOctagon className="h-6 w-6 text-rose-600 shrink-0 mt-0.5" />
            )}
            <div>
              <h2 className="text-sm font-bold">
                {integrity.valid
                  ? "SHA-256 Audit Chain Integrity Verified"
                  : "Audit Chain Tampering Detected"}
              </h2>
              <p className="text-xs mt-1 opacity-80">
                Total Events: {integrity.total_events} &bull; Latest Seq: #{integrity.latest_seq}{" "}
                &bull; Head Hash: <span className="font-mono">{integrity.latest_hash?.slice(0, 16)}…</span>
              </p>
              {integrity.errors?.length > 0 && (
                <ul className="mt-2 list-disc list-inside text-xs font-medium">
                  {integrity.errors.map((e, i) => (
                    <li key={i}>{e}</li>
                  ))}
                </ul>
              )}
            </div>
          </div>

          <Link
            to="/audit-logs"
            className="rounded-lg bg-white/80 hover:bg-white border border-current/20 px-3.5 py-1.5 text-xs font-semibold"
          >
            Inspect All Audit Logs
          </Link>
        </div>
      )}

      <div className="grid gap-5 sm:grid-cols-4">
        {[
          { label: "Total Users", value: stats.users, icon: Users },
          { label: "Documents", value: stats.documents, icon: FileText },
          { label: "Active Shares", value: stats.active_shares, icon: Share2 },
          { label: "Audit Events", value: stats.audit_events, icon: Activity },
        ].map(({ label, value, icon: Icon }) => (
          <div key={label} className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex items-center justify-between text-slate-500">
              <span className="text-xs font-semibold uppercase tracking-wider">{label}</span>
              <Icon className="h-4 w-4 text-indigo-600" />
            </div>
            <p className="mt-2 text-2xl font-bold text-slate-900">{value ?? 0}</p>
          </div>
        ))}
      </div>

      <section className="rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden">
        <div className="border-b border-slate-200 px-6 py-4 flex items-center gap-2">
          <ShieldCheck className="h-4 w-4 text-indigo-600" />
          <h2 className="text-base font-semibold text-slate-900">Registered Users ({users.length})</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
            <thead className="bg-slate-50 text-xs font-semibold uppercase text-slate-500">
              <tr>
                <th className="px-5 py-3">Username</th>
                <th className="px-5 py-3">Email</th>
                <th className="px-5 py-3">Role</th>
                <th className="px-5 py-3">Status</th>
                <th className="px-5 py-3">Created</th>
                <th className="px-5 py-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {users.map((u) => (
                <tr key={u.id}>
                  <td className="px-5 py-3.5 font-medium text-slate-900">{u.username}</td>
                  <td className="px-5 py-3.5 text-slate-600">{u.email}</td>
                  <td className="px-5 py-3.5">
                    <PermissionBadge level={u.role} />
                  </td>
                  <td className="px-5 py-3.5">
                    <span
                      className={`text-xs font-semibold ${
                        u.is_active ? "text-emerald-700" : "text-rose-600"
                      }`}
                    >
                      {u.is_active ? "Active" : "Disabled"}
                    </span>
                  </td>
                  <td className="px-5 py-3.5 text-xs text-slate-500">
                    {formatUtcDate(u.created_at)}
                  </td>
                  <td className="px-5 py-3.5 text-right">
                    <button
                      type="button"
                      onClick={() => handleToggleUser(u)}
                      className="rounded-lg border border-slate-200 px-3 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                    >
                      {u.is_active ? "Disable" : "Enable"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden">
        <div className="border-b border-slate-200 px-6 py-4">
          <h2 className="text-base font-semibold text-slate-900">
            All Platform Documents ({documents.length})
          </h2>
        </div>
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
            <thead className="bg-slate-50 text-xs font-semibold uppercase text-slate-500">
              <tr>
                <th className="px-5 py-3">Title</th>
                <th className="px-5 py-3">Owner</th>
                <th className="px-5 py-3">Size</th>
                <th className="px-5 py-3">Shares</th>
                <th className="px-5 py-3">Uploaded</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {documents.map((d) => (
                <tr key={d.id}>
                  <td className="px-5 py-3.5 font-medium text-slate-900">
                    <Link to={`/documents/${d.id}`} className="hover:text-indigo-600">
                      {d.title}
                    </Link>
                  </td>
                  <td className="px-5 py-3.5 text-slate-600">{d.owner_username}</td>
                  <td className="px-5 py-3.5 text-slate-500">{formatBytes(d.size_bytes)}</td>
                  <td className="px-5 py-3.5 text-slate-600">{d.shared_count ?? 0}</td>
                  <td className="px-5 py-3.5 text-xs text-slate-500">
                    {formatUtcDate(d.created_at)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
