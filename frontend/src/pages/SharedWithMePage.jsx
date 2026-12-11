import { useEffect, useState } from "react";
import api, { getErrorMessage } from "../api/client";
import { Alert } from "../components/Alert";
import { DocumentTable } from "../components/DocumentTable";

export function SharedWithMePage() {
  const [docs, setDocs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    api
      .get("/documents")
      .then((resp) => {
        if (active) setDocs(resp.data.shared_with_me || []);
      })
      .catch((err) => {
        if (active) setError(getErrorMessage(err, "Failed to load shared documents."));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Shared With Me</h1>
        <p className="mt-1 text-sm text-slate-500">
          Files other users have shared with you. Download actions are enforced server-side.
        </p>
      </div>

      <Alert type="error" message={error} onDismiss={() => setError("")} />

      {loading ? (
        <div className="rounded-xl border border-slate-200 bg-white p-10 text-center text-sm text-slate-500">
          Loading shared documents...
        </div>
      ) : (
        <DocumentTable
          documents={docs}
          showOwner={true}
          emptyTitle="No documents shared with you"
          emptyDescription="When someone shares a file with VIEW or DOWNLOAD permission, it appears here."
        />
      )}
    </div>
  );
}
