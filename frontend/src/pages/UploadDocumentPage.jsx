import { Lock, UploadCloud } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import api, { getErrorMessage } from "../api/client";
import { Alert } from "../components/Alert";

export function UploadDocumentPage() {
  const navigate = useNavigate();
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [file, setFile] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!file) {
      setError("Please select a file to upload.");
      return;
    }
    setError("");
    setUploading(true);
    try {
      const formData = new FormData();
      formData.append("title", title);
      if (description.trim()) {
        formData.append("description", description.trim());
      }
      formData.append("file", file);

      const resp = await api.post("/documents", formData, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      navigate(`/documents/${resp.data.document.id}`);
    } catch (err) {
      setError(getErrorMessage(err, "Upload failed."));
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="max-w-2xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Upload Confidential Document</h1>
        <p className="mt-1 text-sm text-slate-500">
          Uploaded files are private by default and stored in a private storage bucket.
        </p>
      </div>

      <Alert type="error" message={error} onDismiss={() => setError("")} />

      <form
        onSubmit={handleSubmit}
        className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm space-y-5"
      >
        <div>
          <label className="block text-sm font-medium text-slate-700">Document Name</label>
          <input
            type="text"
            required
            maxLength={200}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="e.g., Q4 Executive Strategy Brief"
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
          />
        </div>

        <div>
          <label className="block text-sm font-medium text-slate-700">
            Description (optional)
          </label>
          <textarea
            rows={3}
            maxLength={2000}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Context or handling instructions..."
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
          />
        </div>

        <div>
          <label className="block text-sm font-medium text-slate-700 mb-2">File</label>
          <label className="flex flex-col items-center justify-center rounded-xl border-2 border-dashed border-slate-300 bg-slate-50/60 px-6 py-8 cursor-pointer hover:border-indigo-400 transition">
            <UploadCloud className="h-8 w-8 text-indigo-600" />
            <span className="mt-2 text-sm font-medium text-slate-700">
              {file ? file.name : "Click to choose a confidential document"}
            </span>
            <span className="mt-1 text-xs text-slate-500">
              PDF, TXT, CSV, MD, JSON, PNG, JPEG, WEBP, DOC/DOCX, XLS/XLSX (max 10 MB)
            </span>
            <input
              type="file"
              className="hidden"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
            />
          </label>
        </div>

        <div className="flex items-center justify-between pt-2">
          <div className="flex items-center gap-1.5 text-xs text-slate-500">
            <Lock className="h-3.5 w-3.5 text-emerald-600" />
            Private to you until explicitly shared
          </div>
          <button
            type="submit"
            disabled={uploading}
            className="rounded-lg bg-indigo-600 hover:bg-indigo-700 px-5 py-2.5 text-sm font-semibold text-white transition disabled:opacity-50"
          >
            {uploading ? "Uploading..." : "Upload Document"}
          </button>
        </div>
      </form>
    </div>
  );
}
