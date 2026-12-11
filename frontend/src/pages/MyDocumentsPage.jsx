import { Upload } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import api, { getErrorMessage } from "../api/client";
import { Alert } from "../components/Alert";
import { ConfirmModal } from "../components/ConfirmModal";
import { DocumentTable } from "../components/DocumentTable";

export function MyDocumentsPage() {
  const [sections, setSections] = useState({ owned: [], shared_with_me: [], shared_by_me: [] });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [deleting, setDeleting] = useState(false);

  const loadDocuments = useCallback(async () => {
    setLoading(true);
    try {
      const resp = await api.get("/documents");
      setSections(resp.data);
    } catch (err) {
      setError(getErrorMessage(err, "Failed to load documents."));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadDocuments();
  }, [loadDocuments]);

  const confirmDelete = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    setError("");
    try {
      await api.delete(`/documents/${deleteTarget.id}`);
      setSuccess(`Deleted "${deleteTarget.title}" permanently.`);
      setDeleteTarget(null);
      await loadDocuments();
    } catch (err) {
      setError(getErrorMessage(err, "Failed to delete document."));
    } finally {
      setDeleting(false);
    }
  };

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">My Documents</h1>
          <p className="mt-1 text-sm text-slate-500">
            All documents are private by default until you explicitly grant access.
          </p>
        </div>
        <Link
          to="/upload"
          className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 px-4 py-2.5 text-sm font-semibold text-white transition"
        >
          <Upload className="h-4 w-4" />
          Upload Document
        </Link>
      </div>

      <Alert type="error" message={error} onDismiss={() => setError("")} />
      <Alert type="success" message={success} onDismiss={() => setSuccess("")} />

      {loading ? (
        <div className="rounded-xl border border-slate-200 bg-white p-10 text-center text-sm text-slate-500">
          Loading documents...
        </div>
      ) : (
        <div className="space-y-10">
          <section className="space-y-3">
            <h2 className="text-lg font-semibold text-slate-900">
              1. Documents I Own ({sections.owned.length})
            </h2>
            <DocumentTable
              documents={sections.owned}
              showOwner={false}
              showSharingStatus={true}
              onRequestDelete={setDeleteTarget}
              emptyTitle="No owned documents"
              emptyDescription="Upload a document to get started."
            />
          </section>

          <section className="space-y-3">
            <h2 className="text-lg font-semibold text-slate-900">
              2. Documents Shared With Me ({sections.shared_with_me.length})
            </h2>
            <DocumentTable
              documents={sections.shared_with_me}
              showOwner={true}
              emptyTitle="Nothing shared with you"
              emptyDescription="Documents shared with your account will appear here."
            />
          </section>

          <section className="space-y-3">
            <h2 className="text-lg font-semibold text-slate-900">
              3. Documents I Have Shared ({sections.shared_by_me.length})
            </h2>
            <DocumentTable
              documents={sections.shared_by_me}
              showOwner={false}
              showSharingStatus={true}
              onRequestDelete={setDeleteTarget}
              emptyTitle="No active shares"
              emptyDescription="Share an owned document to manage recipients and permissions."
            />
          </section>
        </div>
      )}

      <ConfirmModal
        open={Boolean(deleteTarget)}
        title="Delete Confidential Document?"
        description={`This will permanently remove "${deleteTarget?.title}" from private storage and revoke all existing shares.`}
        confirmLabel="Delete Permanently"
        loading={deleting}
        onConfirm={confirmDelete}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
