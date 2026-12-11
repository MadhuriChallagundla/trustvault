import { ArrowRight, CheckCircle2, EyeOff, Lock, ShieldCheck } from "lucide-react";
import { Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

const FEATURES = [
  {
    icon: Lock,
    title: "Private-by-Default Storage",
    desc: "Every file lives in a private bucket behind non-predictable UUID keys—never exposed via public URLs.",
  },
  {
    icon: EyeOff,
    title: "Immediate Access Revocation",
    desc: "Permissions are verified in MySQL on every request. Revoking a recipient blocks old links immediately.",
  },
  {
    icon: ShieldCheck,
    title: "Tamper-Evident Audit Chain",
    desc: "Every security action is transactionally recorded in an append-only SHA-256 hash-chained audit trail.",
  },
];

export function LandingPage() {
  const { user } = useAuth();

  return (
    <div className="min-h-screen bg-slate-950 text-white flex flex-col">
      <header className="border-b border-slate-800/80">
        <div className="max-w-7xl mx-auto px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="h-8 w-8 rounded-lg bg-indigo-500 flex items-center justify-center">
              <ShieldCheck className="h-4 w-4 text-white" />
            </div>
            <span className="text-lg font-bold tracking-tight">TrustVault</span>
          </div>
          <div className="flex items-center gap-3">
            {user ? (
              <Link
                to="/dashboard"
                className="rounded-lg bg-indigo-600 hover:bg-indigo-500 px-4 py-2 text-sm font-semibold transition"
              >
                Open Dashboard
              </Link>
            ) : (
              <>
                <Link
                  to="/login"
                  className="text-sm font-medium text-slate-300 hover:text-white px-3 py-2"
                >
                  Sign in
                </Link>
                <Link
                  to="/register"
                  className="rounded-lg bg-indigo-600 hover:bg-indigo-500 px-4 py-2 text-sm font-semibold transition"
                >
                  Create account
                </Link>
              </>
            )}
          </div>
        </div>
      </header>

      <main className="flex-1 max-w-7xl mx-auto px-6 py-20 w-full">
        <div className="max-w-3xl">
          <div className="inline-flex items-center gap-2 rounded-full border border-indigo-500/30 bg-indigo-500/10 px-3 py-1 text-xs font-medium text-indigo-300">
            <CheckCircle2 className="h-3.5 w-3.5" />
            Backend-Enforced Confidential Sharing
          </div>
          <h1 className="mt-6 text-4xl sm:text-5xl font-bold tracking-tight leading-tight">
            Share sensitive documents with instant revocation and cryptographic audit integrity.
          </h1>
          <p className="mt-5 text-lg text-slate-400 leading-relaxed">
            TrustVault separates VIEW and DOWNLOAD permissions on the server, streams files
            exclusively through authenticated endpoints, and protects every audit log entry with
            database triggers and SHA-256 hash chaining.
          </p>

          <div className="mt-8 flex flex-wrap gap-4">
            <Link
              to={user ? "/dashboard" : "/register"}
              className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 px-5 py-3 text-sm font-semibold transition"
            >
              {user ? "Go to Dashboard" : "Get started free"}
              <ArrowRight className="h-4 w-4" />
            </Link>
            <Link
              to="/login"
              className="inline-flex items-center gap-2 rounded-lg border border-slate-700 hover:border-slate-500 px-5 py-3 text-sm font-semibold text-slate-200 transition"
            >
              Sign in to workspace
            </Link>
          </div>
        </div>

        <div className="mt-20 grid gap-6 md:grid-cols-3">
          {FEATURES.map(({ icon: Icon, title, desc }) => (
            <div
              key={title}
              className="rounded-xl border border-slate-800 bg-slate-900/60 p-6"
            >
              <div className="h-10 w-10 rounded-lg bg-indigo-500/10 border border-indigo-500/20 flex items-center justify-center text-indigo-400">
                <Icon className="h-5 w-5" />
              </div>
              <h2 className="mt-4 text-base font-semibold text-white">{title}</h2>
              <p className="mt-2 text-sm text-slate-400 leading-relaxed">{desc}</p>
            </div>
          ))}
        </div>
      </main>
    </div>
  );
}
