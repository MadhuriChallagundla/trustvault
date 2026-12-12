import { ArrowLeft, Download, Eye, Share2, ShieldAlert, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import api, { getDownloadUrl, getErrorMessage } from "../api/client";
import { Alert } from "../components/Alert";
import { ConfirmModal } from "../components/ConfirmModal";
import { PermissionBadge } from "../components/PermissionBadge";
import { formatBytes, formatUtcDate } from "../utils/format";

export function DocumentDetailsPage() {
  const { id } = useParams();
  const navigate = useNavigate();

  const [doc, setDoc] = useState(null);
  const [previewUrl, setPreviewUrl] = useState(null);
  const [textContent, setTextContent] = useState(null);
  const [loading, setLoading] = useState(true);
  const [previewError, setPreviewError] = useState("");
  const [error, setError] = useState("");
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);

  useEffect(() => {
    let active = true;
    let createdObjectUrl = null;

    async function load() {
      setLoading(true);
      setError("");
      setPreviewError("");
      setTextContent(null);
      setPreviewUrl(null);
      try {
        const metaResp = await api.get(`/documents/${id}`);
        if (!active) return;
        const metadata = metaResp.data.document;
        setDoc(metadata);

        const viewResp = await api.get(`/documents/${id}/view`, {
          responseType: "blob",
        });
        if (!active) return;

        const mime = metadata.mime_type || viewResp.data.type || "";
        if (mime.startsWith("text/") || mime === "application/json") {
          const text = await viewResp.data.text();
          if (active) setTextContent(text);
        } else if (mime === "application/pdf" || mime.startsWith("image/")) {
          createdObjectUrl = URL.createObjectURL(viewResp.data);
          if (active) setPreviewUrl(createdObjectUrl);
        }
      } catch (err) {
        if (active) setError(getErrorMessage(err, "Unable to access this document."));
      } finally {
        if (active) setLoading(false);
      }
    }

    load();
    return () => {
      active = false;
      if (createdObjectUrl) {
        URL.revokeObjectURL(createdObjectUrl);
      }
    };
  }, [id]);

  const handleDelete = async () => {
    setDeleting(true);
    try {
      await api.delete(`/documents/${id}`);
      navigate("/documents");
    } catch (err) {
      setError(getErrorMessage(err, "Failed to delete document."));
      setConfirmOpen(false);
    } finally {
      setDeleting(false);
    }
  };

  if (loading) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-12 text-center text-sm text-slate-500">
        Authorising and streaming document...
      </div>
    );
  }

  if (error && !doc) {
    return (
      <div className="space-y-4">
        <Link
          to="/documents"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-slate-900"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Documents
        </Link>
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-8 text-center">
          <ShieldAlert className="mx-auto h-8 w-8 text-rose-600" />
          <h2 className="mt-3 text-base font-semibold text-rose-900">Access Refused</h2>
          <p className="mt-1 text-sm text-rose-700">{error}</p>
        </div>
      </div>
    );
  }

  const canDownload = ["OWNER", "DOWNLOAD", "ADMIN"].includes(doc?.permission);
  const canManage = ["OWNER", "ADMIN"].includes(doc?.permission);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <Link
            to="/documents"
            className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-500 hover:text-slate-800 mb-2"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to My Documents
          </Link>
          <div className="flex items-center gap-3">
            <h1 className="text-2xl font-bold text-slate-900">{doc.title}</h1>
            <PermissionBadge level={doc.permission} />
          </div>
          {doc.description && (
            <p className="mt-1 text-sm text-slate-600">{doc.description}</p>
          )}
        </div>

        <div className="flex items-center gap-2.5">
          {canDownload && (
            <a
              href={getDownloadUrl(doc.id)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 px-4 py-2 text-sm font-semibold text-white transition"
            >
              <Download className="h-4 w-4" />
              Download
            </a>
          )}
          {canManage && (
            <>
              <Link
                to={`/documents/${doc.id}/share`}
                className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 px-4 py-2 text-sm font-semibold text-white transition"
              >
                <Share2 className="h-4 w-4" />
                Manage Sharing
              </Link>
              <button
                type="button"
                onClick={() => setConfirmOpen(true)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-rose-200 bg-white px-3.5 py-2 text-sm font-semibold text-rose-600 hover:bg-rose-50"
              >
                <Trash2 className="h-4 w-4" />
                Delete
              </button>
            </>
          )}
        </div>
      </div>

      <Alert type="error" message={error || previewError} />

      {doc.permission === "VIEW" && (
        <Alert
          type="info"
          message="You hold VIEW permission. Inline viewing is permitted, while the application download functionality is disabled and enforced server-side."
        />
      )}

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 rounded-xl border border-slate-200 bg-white p-4 text-sm shadow-sm">
        <div>
          <p className="text-xs text-slate-500">Original File</p>
          <p className="font-medium text-slate-900 truncate">{doc.original_filename}</p>
        </div>
        <div>
          <p className="text-xs text-slate-500">Owner</p>
          <p className="font-medium text-slate-900">{doc.owner_username}</p>
        </div>
        <div>
          <p className="text-xs text-slate-500">Size / Type</p>
          <p className="font-medium text-slate-900">
            {formatBytes(doc.size_bytes)} &bull; {doc.mime_type}
          </p>
        </div>
        <div>
          <p className="text-xs text-slate-500">Uploaded</p>
          <p className="font-medium text-slate-900">{formatUtcDate(doc.created_at)}</p>
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden">
        <div className="border-b border-slate-200 bg-slate-50 px-5 py-3 flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-600">
          <Eye className="h-4 w-4 text-indigo-600" />
          Secure Inline Viewer (Streamed via Backend)
        </div>

        <div className="p-4">
          {textContent !== null ? (
            <pre className="max-h-[540px] overflow-auto rounded-lg bg-slate-950 p-5 text-xs text-slate-100 font-mono whitespace-pre-wrap">
              {textContent}
            </pre>
          ) : previewUrl && doc.mime_type === "application/pdf" ? (
            <iframe
              title={doc.title}
              src={previewUrl}
              className="w-full h-[600px] rounded-lg border border-slate-200"
            />
          ) : previewUrl && doc.mime_type.startsWith("image/") ? (
            <img
              src={previewUrl}
              alt={doc.title}
              className="max-h-[600px] mx-auto rounded-lg border border-slate-200"
            />
          ) : (
            <div className="py-12 text-center text-sm text-slate-500">
              Inline browser preview is not available for <span className="font-medium">{doc.mime_type}</span>.
              {canDownload ? " Use the Download button above to open it locally." : ""}
            </div>
          )}
        </div>
      </div>

      <ConfirmModal
        open={confirmOpen}
        title="Delete Confidential Document?"
        description={`Permanently delete "${doc.title}" from private storage and PostgreSQL?`}
        confirmLabel="Delete Permanently"
        loading={deleting}
        onConfirm={handleDelete}
        onCancel={() => setConfirmOpen(false)}
      />
    </div>
  );
}
