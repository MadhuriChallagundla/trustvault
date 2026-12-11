import { FileText, Share2, Shield, Upload } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import api, { getErrorMessage } from "../api/client";
import { Alert } from "../components/Alert";
import { DocumentTable } from "../components/DocumentTable";
import { useAuth } from "../context/AuthContext";

export function DashboardPage() {
  const { user } = useAuth();
  const [sections, setSections] = useState({ owned: [], shared_with_me: [], shared_by_me: [] });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    api
      .get("/documents")
      .then((resp) => {
        if (active) setSections(resp.data);
      })
      .catch((err) => {
        if (active) setError(getErrorMessage(err, "Failed to load dashboard."));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const stats = [
    { label: "Documents I Own", value: sections.owned.length, icon: FileText, to: "/documents" },
    { label: "Shared With Me", value: sections.shared_with_me.length, icon: Share2, to: "/shared-with-me" },
    { label: "Documents I Shared", value: sections.shared_by_me.length, icon: Shield, to: "/documents" },
  ];

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Welcome back, {user?.username}</h1>
          <p className="mt-1 text-sm text-slate-500">
            Manage confidential files, permissions, and revocation from one place.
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

      <div className="grid gap-5 sm:grid-cols-3">
        {stats.map(({ label, value, icon: Icon, to }) => (
          <Link
            key={label}
            to={to}
            className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm hover:border-indigo-300 transition"
          >
            <div className="flex items-center justify-between">
              <span className="text-sm font-medium text-slate-500">{label}</span>
              <Icon className="h-5 w-5 text-indigo-600" />
            </div>
            <p className="mt-3 text-3xl font-bold text-slate-900">
              {loading ? "—" : value}
            </p>
          </Link>
        ))}
      </div>

      <section className="space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-semibold text-slate-900">Recent Owned Documents</h2>
          <Link to="/documents" className="text-sm font-medium text-indigo-600 hover:text-indigo-500">
            View all
          </Link>
        </div>

        {loading ? (
          <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
            Loading your vault...
          </div>
        ) : (
          <DocumentTable
            documents={sections.owned.slice(0, 5)}
            showOwner={false}
            showSharingStatus={true}
            emptyTitle="No documents uploaded yet"
            emptyDescription="Upload a confidential file to start sharing securely."
          />
        )}
      </section>
    </div>
  );
}
