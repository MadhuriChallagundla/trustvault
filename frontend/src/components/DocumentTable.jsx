import { Download, Eye, FileText, Share2, Trash2 } from "lucide-react";
import { Link } from "react-router-dom";
import { getDownloadUrl } from "../api/client";
import { formatBytes, formatUtcDate } from "../utils/format";
import { PermissionBadge } from "./PermissionBadge";

export function DocumentTable({
  documents,
  emptyTitle,
  emptyDescription,
  showOwner = true,
  showSharingStatus = false,
  onRequestDelete,
}) {
  if (!documents || documents.length === 0) {
    return (
      <div className="rounded-xl border border-dashed border-slate-300 bg-white p-10 text-center">
        <FileText className="mx-auto h-8 w-8 text-slate-400" />
        <h3 className="mt-3 text-sm font-semibold text-slate-900">{emptyTitle}</h3>
        <p className="mt-1 text-sm text-slate-500">{emptyDescription}</p>
      </div>
    );
  }

  return (
    <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
      <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
        <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-500">
          <tr>
            <th className="px-5 py-3.5">Document</th>
            {showOwner && <th className="px-5 py-3.5">Owner</th>}
            <th className="px-5 py-3.5">Uploaded</th>
            <th className="px-5 py-3.5">Permission</th>
            {showSharingStatus && <th className="px-5 py-3.5">Sharing Status</th>}
            <th className="px-5 py-3.5 text-right">Actions</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {documents.map((doc) => {
            const canDownload = ["OWNER", "DOWNLOAD", "ADMIN"].includes(doc.permission);
            const canManage = ["OWNER", "ADMIN"].includes(doc.permission);

            return (
              <tr key={doc.id} className="hover:bg-slate-50/70 transition">
                <td className="px-5 py-4">
                  <Link
                    to={`/documents/${doc.id}`}
                    className="font-semibold text-slate-900 hover:text-indigo-600"
                  >
                    {doc.title}
                  </Link>
                  <p className="text-xs text-slate-500 mt-0.5">
                    {doc.original_filename} &bull; {formatBytes(doc.size_bytes)}
                  </p>
                </td>
                {showOwner && (
                  <td className="px-5 py-4 text-slate-700">{doc.owner_username || "—"}</td>
                )}
                <td className="px-5 py-4 text-slate-500 whitespace-nowrap">
                  {formatUtcDate(doc.created_at)}
                </td>
                <td className="px-5 py-4">
                  <PermissionBadge level={doc.permission} />
                </td>
                {showSharingStatus && (
                  <td className="px-5 py-4 text-xs text-slate-600">
                    {doc.is_shared
                      ? `Shared (${doc.shared_count})`
                      : "Private (only you)"}
                  </td>
                )}
                <td className="px-5 py-4">
                  <div className="flex items-center justify-end gap-2">
                    <Link
                      to={`/documents/${doc.id}`}
                      title="View document"
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
                    >
                      <Eye className="h-3.5 w-3.5" />
                      View
                    </Link>

                    {canDownload && (
                      <a
                        href={getDownloadUrl(doc.id)}
                        title="Download document"
                        className="inline-flex items-center gap-1 rounded-lg border border-emerald-200 bg-emerald-50 px-2.5 py-1.5 text-xs font-medium text-emerald-700 hover:bg-emerald-100"
                      >
                        <Download className="h-3.5 w-3.5" />
                        Download
                      </a>
                    )}

                    {canManage && (
                      <Link
                        to={`/documents/${doc.id}/share`}
                        title="Manage sharing"
                        className="inline-flex items-center gap-1 rounded-lg border border-indigo-200 bg-indigo-50 px-2.5 py-1.5 text-xs font-medium text-indigo-700 hover:bg-indigo-100"
                      >
                        <Share2 className="h-3.5 w-3.5" />
                        Share
                      </Link>
                    )}

                    {canManage && onRequestDelete && (
                      <button
                        type="button"
                        onClick={() => onRequestDelete(doc)}
                        title="Delete document"
                        className="inline-flex items-center gap-1 rounded-lg border border-rose-200 px-2.5 py-1.5 text-xs font-medium text-rose-600 hover:bg-rose-50"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </div>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
