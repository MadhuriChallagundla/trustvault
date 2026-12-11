import { ArrowLeft, Search, ShieldOff, UserPlus } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import api, { getErrorMessage } from "../api/client";
import { Alert } from "../components/Alert";
import { ConfirmModal } from "../components/ConfirmModal";
import { PermissionBadge } from "../components/PermissionBadge";

export function ShareDocumentPage() {
  const { id } = useParams();
  const [doc, setDoc] = useState(null);
  const [shares, setShares] = useState([]);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState([]);
  const [selectedUser, setSelectedUser] = useState(null);
  const [permission, setPermission] = useState("VIEW");
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [revokeTarget, setRevokeTarget] = useState(null);
  const [revoking, setRevoking] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const loadData = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [docResp, sharesResp] = await Promise.all([
        api.get(`/documents/${id}`),
        api.get(`/documents/${id}/shares`),
      ]);
      setDoc(docResp.data.document);
      setShares(sharesResp.data.shares);
    } catch (err) {
      setError(getErrorMessage(err, "Unable to manage sharing for this document."));
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  useEffect(() => {
    const trimmed = query.trim();
    if (!trimmed) {
      setResults([]);
      return;
    }
    const timer = setTimeout(async () => {
      try {
        const resp = await api.get(`/users/search?q=${encodeURIComponent(trimmed)}`);
        setResults(resp.data.users || []);
      } catch {
        setResults([]);
      }
    }, 200);
    return () => clearTimeout(timer);
  }, [query]);

  const handleGrant = async (e) => {
    e.preventDefault();
    if (!selectedUser) {
      setError("Select a registered user first.");
      return;
    }
    setSubmitting(true);
    setError("");
    setSuccess("");
    try {
      await api.post(`/documents/${id}/shares`, {
        user_id: selectedUser.id,
        permission,
      });
      setSuccess(`Granted ${permission} permission to ${selectedUser.username}.`);
      setSelectedUser(null);
      setQuery("");
      setResults([]);
      await loadData();
    } catch (err) {
      setError(getErrorMessage(err, "Failed to share document."));
    } finally {
      setSubmitting(false);
    }
  };

  const handlePermissionChange = async (userId, nextPermission) => {
    setError("");
    setSuccess("");
    try {
      await api.patch(`/documents/${id}/shares/${userId}`, { permission: nextPermission });
      setSuccess(`Updated permission to ${nextPermission}.`);
      await loadData();
    } catch (err) {
      setError(getErrorMessage(err, "Failed to update permission."));
    }
  };

  const confirmRevoke = async () => {
    if (!revokeTarget) return;
    setRevoking(true);
    setError("");
    setSuccess("");
    try {
      await api.delete(`/documents/${id}/shares/${revokeTarget.user_id}`);
      setSuccess(`Immediately revoked access for ${revokeTarget.username}.`);
      setRevokeTarget(null);
      await loadData();
    } catch (err) {
      setError(getErrorMessage(err, "Failed to revoke access."));
    } finally {
      setRevoking(false);
    }
  };

  if (loading) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-10 text-center text-sm text-slate-500">
        Loading sharing settings...
      </div>
    );
  }

  return (
    <div className="max-w-4xl space-y-6">
      <div>
        <Link
          to={`/documents/${id}`}
          className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-500 hover:text-slate-800 mb-2"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Document Details
        </Link>
        <h1 className="text-2xl font-bold text-slate-900">
          Share &ldquo;{doc?.title}&rdquo;
        </h1>
        <p className="mt-1 text-sm text-slate-500">
          Grant VIEW or DOWNLOAD access, modify levels, or revoke immediately.
        </p>
      </div>

      <Alert type="error" message={error} onDismiss={() => setError("")} />
      <Alert type="success" message={success} onDismiss={() => setSuccess("")} />

      <form
        onSubmit={handleGrant}
        className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm space-y-4"
      >
        <h2 className="text-base font-semibold text-slate-900">Grant Access</h2>

        <div className="grid gap-4 sm:grid-cols-3">
          <div className="sm:col-span-2 relative">
            <label className="block text-xs font-medium text-slate-600 mb-1">
              Search Registered User (username or email)
            </label>
            <div className="relative">
              <Search className="h-4 w-4 text-slate-400 absolute left-3 top-2.5" />
              <input
                type="text"
                value={selectedUser ? `${selectedUser.username} (${selectedUser.email})` : query}
                onChange={(e) => {
                  setSelectedUser(null);
                  setQuery(e.target.value);
                }}
                placeholder="Search by username or email..."
                className="w-full rounded-lg border border-slate-300 pl-9 pr-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
              />
            </div>

            {results.length > 0 && !selectedUser && (
              <ul className="absolute z-20 mt-1 w-full rounded-lg border border-slate-200 bg-white shadow-lg divide-y divide-slate-100 max-h-52 overflow-auto">
                {results.map((u) => (
                  <li key={u.id}>
                    <button
                      type="button"
                      onClick={() => {
                        setSelectedUser(u);
                        setResults([]);
                      }}
                      className="w-full text-left px-3.5 py-2 text-sm hover:bg-indigo-50 flex items-center justify-between"
                    >
                      <span className="font-medium text-slate-900">{u.username}</span>
                      <span className="text-xs text-slate-500">{u.email}</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">
              Permission Level
            </label>
            <select
              value={permission}
              onChange={(e) => setPermission(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
            >
              <option value="VIEW">VIEW (inline only)</option>
              <option value="DOWNLOAD">DOWNLOAD (view &amp; download)</option>
            </select>
          </div>
        </div>

        <button
          type="submit"
          disabled={submitting || !selectedUser}
          className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 px-4 py-2 text-sm font-semibold text-white transition disabled:opacity-50"
        >
          <UserPlus className="h-4 w-4" />
          {submitting ? "Sharing..." : "Grant Permission"}
        </button>
      </form>

      <section className="rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden">
        <div className="border-b border-slate-200 px-6 py-4">
          <h2 className="text-base font-semibold text-slate-900">
            Users With Current Access ({shares.length})
          </h2>
        </div>

        {shares.length === 0 ? (
          <p className="p-8 text-center text-sm text-slate-500">
            This document is currently private. No recipients have access.
          </p>
        ) : (
          <div className="divide-y divide-slate-100">
            {shares.map((s) => (
              <div
                key={s.id}
                className="px-6 py-4 flex flex-wrap items-center justify-between gap-4"
              >
                <div>
                  <p className="text-sm font-semibold text-slate-900">{s.username}</p>
                  <p className="text-xs text-slate-500">{s.email}</p>
                </div>

                <div className="flex items-center gap-3">
                  <PermissionBadge level={s.permission} />
                  <select
                    aria-label={`Permission for ${s.username}`}
                    value={s.permission}
                    onChange={(e) => handlePermissionChange(s.user_id, e.target.value)}
                    className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-medium text-slate-700"
                  >
                    <option value="VIEW">VIEW</option>
                    <option value="DOWNLOAD">DOWNLOAD</option>
                  </select>
                  <button
                    type="button"
                    onClick={() => setRevokeTarget(s)}
                    className="inline-flex items-center gap-1 rounded-lg border border-rose-200 bg-rose-50 px-3 py-1.5 text-xs font-semibold text-rose-700 hover:bg-rose-100"
                  >
                    <ShieldOff className="h-3.5 w-3.5" />
                    Revoke
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      <ConfirmModal
        open={Boolean(revokeTarget)}
        title="Revoke Access Immediately?"
        description={`${revokeTarget?.username} will lose view and download access on the very next server request.`}
        confirmLabel="Revoke Access"
        loading={revoking}
        onConfirm={confirmRevoke}
        onCancel={() => setRevokeTarget(null)}
      />
    </div>
  );
}
