"use client";

import { useState, useCallback, useRef } from "react";
import { useAuth } from "@/lib/auth";
// History is stored client-side; see /history

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

type ViewMode = "standard" | "inspector";
type Tab = "rewrite" | "inspect" | "clean";

interface RewriteResult {
  original: string;
  rewritten: string;
  similarity: number;
  token_change_ratio: number;
  validation_passed: boolean;
  warnings: string[];
  diff_html?: string;
  report: Record<string, unknown>;
  disclaimer: string;
  passes_used: number;
}

interface InspectFinding {
  position: number;
  codepoint: string;
  name: string;
  category: string;
}

export default function Home() {
  const { user } = useAuth();
  const [text, setText] = useState("");
  const [view, setView] = useState<ViewMode>("standard");
  const [loading, setLoading] = useState(false);
  const [loadingMsg, setLoadingMsg] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<RewriteResult | null>(null);
  const [findings, setFindings] = useState<InspectFinding[]>([]);
  const [aggressive, setAggressive] = useState(false);
  const [multipass, setMultipass] = useState(false);
  const [activeTab, setActiveTab] = useState<Tab>("rewrite");
  const [fileName, setFileName] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const wordCount = text.trim() ? text.trim().split(/\s+/).length : 0;

  const callApi = useCallback(async (endpoint: string, body: object, msg = "Processing…") => {
    setLoading(true);
    setLoadingMsg(msg);
    setError(null);
    try {
      const headers: Record<string, string> = { "Content-Type": "application/json" };
      if (user?.email) headers["X-User-Email"] = user.email;
      if (user?.plan) headers["X-SansTrace-Plan"] = user.plan;
      const res = await fetch(`${API_BASE}${endpoint}`, {
        method: "POST",
        headers,
        body: JSON.stringify(body),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(typeof err.detail === "string" ? err.detail : `Request failed (${res.status})`);
      }
      return await res.json();
    } catch (e: unknown) {
      const message = e instanceof Error ? e.message : "Network error – is the backend running?";
      setError(message);
      return null;
    } finally {
      setLoading(false);
      setLoadingMsg("");
    }
  }, [user]);

  const handleRewrite = async () => {
    if (!text.trim()) return;
    const data = await callApi(
      "/rewrite",
      { text, aggressive, multipass },
      multipass ? "Multipass rewrite in progress…" : aggressive ? "Aggressive rewrite…" : "Rewriting…"
    );
    if (data) {
      setResult(data);
      setFindings([]);
      try {
        const raw = localStorage.getItem("sanstrace-history");
        const list = raw ? JSON.parse(raw) : [];
        list.unshift({
          id: "h_" + Date.now(),
          date: new Date().toISOString(),
          preview: (data.rewritten || "").slice(0, 120),
          similarity: data.similarity,
          tokenChange: data.token_change_ratio,
          mode: data.report?.mode || "rewrite",
        });
        localStorage.setItem("sanstrace-history", JSON.stringify(list.slice(0, 50)));
      } catch {}
    }
  };

  const handleInspect = async () => {
    if (!text.trim()) return;
    const data = await callApi("/inspect", { text }, "Scanning for invisible characters…");
    if (data) {
      setFindings(data.findings || []);
      setResult(null);
    }
  };

  const handleClean = async () => {
    if (!text.trim()) return;
    const data = await callApi("/clean", { text }, "Cleaning Unicode…");
    if (data) {
      setResult({
        original: text,
        rewritten: data.cleaned_text,
        similarity: 1,
        token_change_ratio: 0,
        validation_passed: true,
        warnings: [],
        report: data.report,
        disclaimer: data.disclaimer,
        passes_used: 0,
      });
      setFindings([]);
    }
  };

  const handleFile = async (file: File) => {
    const allowed = [".txt", ".md", ".docx", ".pdf"];
    const ext = file.name.toLowerCase().slice(file.name.lastIndexOf("."));
    if (!allowed.includes(ext)) {
      setError("Supported formats: .txt, .md, .docx, .pdf");
      return;
    }
    if (file.size > 15 * 1024 * 1024) {
      setError("File too large (max 15 MB)");
      return;
    }

    setLoading(true);
    setLoadingMsg(`Uploading & processing ${file.name}…`);
    setError(null);
    setFileName(file.name);

    try {
      const form = new FormData();
      form.append("file", file);
      form.append("aggressive", String(aggressive));
      form.append("multipass", String(multipass));

      const headers: Record<string, string> = {};
      if (user?.email) headers["X-User-Email"] = user.email;
      if (user?.plan) headers["X-SansTrace-Plan"] = user.plan;
      const res = await fetch(`${API_BASE}/upload-rewrite`, {
        method: "POST",
        headers,
        body: form,
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(typeof err.detail === "string" ? err.detail : `Upload failed (${res.status})`);
      }
      const data = await res.json();
      setResult(data);
      setFindings([]);
      // also put extracted text into the box for transparency
      if (data.original) setText(data.original);
    } catch (e: unknown) {
      const message = e instanceof Error ? e.message : "Upload failed";
      setError(message);
    } finally {
      setLoading(false);
      setLoadingMsg("");
    }
  };

  const onFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) handleFile(file);
    e.target.value = "";
  };

  const renderInspectorText = (src: string) => {
    if (!findings.length) return <span className="whitespace-pre-wrap">{src}</span>;
    const parts: React.ReactNode[] = [];
    let last = 0;
    const sorted = [...findings].sort((a, b) => a.position - b.position);
    sorted.forEach((f, idx) => {
      if (f.position > last) {
        parts.push(<span key={`t-${idx}`}>{src.slice(last, f.position)}</span>);
      }
      parts.push(
        <span key={`h-${idx}`} className="inspector-highlight" title={`${f.codepoint} ${f.name}`}>
          {src[f.position] || "·"}
        </span>
      );
      last = f.position + 1;
    });
    if (last < src.length) parts.push(<span key="end">{src.slice(last)}</span>);
    return <span className="whitespace-pre-wrap">{parts}</span>;
  };

  const copyResult = () => {
    if (result?.rewritten) {
      navigator.clipboard.writeText(result.rewritten);
    }
  };

  return (
    <div className="min-h-screen relative">
      {/* Loading overlay */}
      {loading && (
        <div className="fixed inset-0 z-50 bg-black/20 backdrop-blur-sm flex items-center justify-center">
          <div className="bg-white rounded-2xl shadow-xl px-8 py-6 flex flex-col items-center gap-3 max-w-xs">
            <div className="w-10 h-10 border-4 border-orange-200 border-t-orange-600 rounded-full animate-spin" />
            <p className="text-sm font-medium text-gray-800 text-center">{loadingMsg || "Working…"}</p>
            <p className="text-xs text-gray-500">This may take a few seconds</p>
          </div>
        </div>
      )}

      {/* Header */}
      <header className="border-b border-[var(--border)] bg-white/80 backdrop-blur sticky top-0 z-20">
        <div className="max-w-5xl mx-auto px-4 py-3 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <span className="text-xl font-semibold tracking-tight">
              Sans<span className="text-[var(--accent)]">Trace</span>
            </span>
            <span className="text-xs text-[var(--muted)] hidden sm:inline">MVP v0.2</span>
          </div>
          <div className="text-xs text-[var(--muted)] hidden sm:block">API: {API_BASE}</div>
        </div>
      </header>

      <main className="max-w-5xl mx-auto px-4 py-8 space-y-6">
        <div className="text-center space-y-2">
          <h1 className="text-3xl sm:text-4xl font-bold tracking-tight">
            See what&apos;s hiding in your text
          </h1>
          <p className="text-[var(--muted)] max-w-xl mx-auto">
            Remove invisible characters and reduce statistical AI patterns while preserving meaning.
          </p>
        </div>

        {/* Tabs */}
        <div className="flex gap-1 p-1 bg-white border border-[var(--border)] rounded-xl w-fit mx-auto">
          {(["rewrite", "inspect", "clean"] as Tab[]).map((tab) => (
            <button
              key={tab}
              onClick={() => setActiveTab(tab)}
              className={`px-4 py-2 rounded-lg text-sm font-medium capitalize transition ${
                activeTab === tab
                  ? "bg-[var(--accent)] text-white"
                  : "text-[var(--muted)] hover:bg-gray-50"
              }`}
            >
              {tab}
            </button>
          ))}
        </div>

        {/* Input card */}
        <div className="bg-white border border-[var(--border)] rounded-2xl shadow-sm overflow-hidden">
          <div className="flex items-center justify-between px-4 py-2 border-b border-[var(--border)] bg-gray-50/80">
            <div className="flex gap-2">
              <button
                onClick={() => setView("standard")}
                className={`text-xs px-3 py-1 rounded-full ${
                  view === "standard" ? "bg-white shadow border" : "text-[var(--muted)]"
                }`}
              >
                Standard
              </button>
              <button
                onClick={() => setView("inspector")}
                className={`text-xs px-3 py-1 rounded-full ${
                  view === "inspector" ? "bg-white shadow border" : "text-[var(--muted)]"
                }`}
              >
                Inspector
              </button>
            </div>
            <div className="flex items-center gap-3">
              {fileName && (
                <span className="text-xs text-[var(--muted)] truncate max-w-[140px]" title={fileName}>
                  📄 {fileName}
                </span>
              )}
              <span className="text-xs text-[var(--muted)]">
                {wordCount} words · {text.length} chars
              </span>
            </div>
          </div>

          <textarea
            value={text}
            onChange={(e) => {
              setText(e.target.value);
              setFileName(null);
            }}
            placeholder="Paste text here, or upload a file below…"
            rows={10}
            disabled={loading}
            className="w-full px-4 py-3 resize-y focus:outline-none text-[15px] leading-relaxed bg-transparent disabled:opacity-60"
          />

          {/* Options + actions */}
          <div className="px-4 py-3 border-t border-[var(--border)] flex flex-wrap items-center gap-3 justify-between bg-gray-50/50">
            <div className="flex flex-wrap items-center gap-4 text-sm">
              {activeTab === "rewrite" && (
                <>
                  <label className={`flex items-center gap-2 select-none ${user?.plan !== "pro" ? "opacity-50" : "cursor-pointer"}`}>
                    <input
                      type="checkbox"
                      checked={aggressive && user?.plan === "pro"}
                      onChange={(e) => setAggressive(e.target.checked)}
                      disabled={loading || user?.plan !== "pro"}
                      className="rounded border-gray-300"
                    />
                    Aggressive {user?.plan !== "pro" && <span className="text-[10px] text-[var(--accent)]">Pro</span>}
                  </label>
                  <label className={`flex items-center gap-2 select-none ${user?.plan !== "pro" ? "opacity-50" : "cursor-pointer"}`}>
                    <input
                      type="checkbox"
                      checked={multipass && user?.plan === "pro"}
                      onChange={(e) => setMultipass(e.target.checked)}
                      disabled={loading || user?.plan !== "pro"}
                      className="rounded border-gray-300"
                    />
                    Multipass {user?.plan !== "pro" && <span className="text-[10px] text-[var(--accent)]">Pro</span>}
                  </label>
                </>
              )}
              {/* File upload */}
              <input
                ref={fileRef}
                type="file"
                accept=".txt,.md,.docx,.pdf"
                className="hidden"
                onChange={onFileChange}
              />
              <button
                type="button"
                onClick={() => fileRef.current?.click()}
                disabled={loading}
                className="text-sm text-[var(--muted)] hover:text-[var(--accent)] underline-offset-2 hover:underline disabled:opacity-50"
              >
                Upload file
              </button>
            </div>
            <button
              onClick={
                activeTab === "rewrite"
                  ? handleRewrite
                  : activeTab === "inspect"
                  ? handleInspect
                  : handleClean
              }
              disabled={loading || !text.trim()}
              className="px-5 py-2 bg-[var(--accent)] text-white rounded-lg text-sm font-medium disabled:opacity-50 hover:bg-orange-700 transition min-w-[100px]"
            >
              {loading
                ? "…"
                : activeTab === "rewrite"
                ? "Rewrite"
                : activeTab === "inspect"
                ? "Inspect"
                : "Clean"}
            </button>
          </div>
        </div>

        {/* Error */}
        {error && (
          <div className="bg-red-50 border border-red-200 text-red-800 rounded-xl px-4 py-3 text-sm flex justify-between items-start gap-3">
            <span>{error}</span>
            <button onClick={() => setError(null)} className="text-red-600 hover:text-red-800 text-xs shrink-0">
              Dismiss
            </button>
          </div>
        )}

        {/* Inspector findings */}
        {findings.length > 0 && (
          <div className="bg-white border border-[var(--border)] rounded-2xl p-5 space-y-3">
            <h2 className="font-semibold">Invisible characters found: {findings.length}</h2>
            <div className="text-sm leading-relaxed border rounded-lg p-3 bg-amber-50/50 max-h-48 overflow-auto">
              {renderInspectorText(text)}
            </div>
            <ul className="text-xs text-[var(--muted)] space-y-1 max-h-40 overflow-auto">
              {findings.slice(0, 50).map((f, i) => (
                <li key={i}>
                  pos {f.position}: {f.codepoint} — {f.name}
                </li>
              ))}
              {findings.length > 50 && <li>…and {findings.length - 50} more</li>}
            </ul>
          </div>
        )}

        {/* Result */}
        {result && (
          <div className="bg-white border border-[var(--border)] rounded-2xl overflow-hidden">
            <div className="px-5 py-3 border-b border-[var(--border)] flex flex-wrap gap-4 text-sm bg-gray-50/80 items-center justify-between">
              <div className="flex flex-wrap gap-4">
                <div>
                  <span className="text-[var(--muted)]">Similarity </span>
                  <span
                    className={
                      result.similarity >= 0.88
                        ? "text-[var(--success)] font-medium"
                        : "text-[var(--warn)] font-medium"
                    }
                  >
                    {(result.similarity * 100).toFixed(1)}%
                  </span>
                </div>
                <div>
                  <span className="text-[var(--muted)]">Token change </span>
                  <span className="font-medium">{(result.token_change_ratio * 100).toFixed(1)}%</span>
                </div>
                <div>
                  <span className="text-[var(--muted)]">Validation </span>
                  <span
                    className={
                      result.validation_passed
                        ? "text-[var(--success)] font-medium"
                        : "text-[var(--warn)] font-medium"
                    }
                  >
                    {result.validation_passed ? "Passed" : "Review"}
                  </span>
                </div>
                {result.passes_used > 0 && (
                  <div>
                    <span className="text-[var(--muted)]">Passes </span>
                    <span className="font-medium">{result.passes_used}</span>
                  </div>
                )}
              </div>
              <button
                onClick={copyResult}
                className="text-xs px-3 py-1 rounded-lg border border-[var(--border)] hover:bg-white transition"
              >
                Copy result
              </button>
            </div>

            {result.warnings.length > 0 && (
              <div className="px-5 py-2 bg-amber-50 text-amber-900 text-sm space-y-1">
                {result.warnings.map((w, i) => (
                  <p key={i}>⚠ {w}</p>
                ))}
              </div>
            )}

            <div className="grid md:grid-cols-2 divide-y md:divide-y-0 md:divide-x divide-[var(--border)]">
              <div className="p-4">
                <h3 className="text-xs font-semibold text-[var(--muted)] uppercase mb-2">Original</h3>
                <div className="text-sm whitespace-pre-wrap leading-relaxed max-h-80 overflow-auto">
                  {result.original}
                </div>
              </div>
              <div className="p-4">
                <h3 className="text-xs font-semibold text-[var(--muted)] uppercase mb-2">Result</h3>
                <div className="text-sm whitespace-pre-wrap leading-relaxed max-h-80 overflow-auto">
                  {result.rewritten}
                </div>
              </div>
            </div>

            {result.diff_html && (
              <div className="px-4 py-3 border-t border-[var(--border)]">
                <h3 className="text-xs font-semibold text-[var(--muted)] uppercase mb-2">Diff</h3>
                <div
                  className="text-sm leading-relaxed max-h-48 overflow-auto"
                  dangerouslySetInnerHTML={{ __html: result.diff_html }}
                />
              </div>
            )}

            <div className="px-5 py-3 border-t border-[var(--border)] bg-gray-50 text-xs text-[var(--muted)] leading-relaxed">
              {result.disclaimer}
            </div>
          </div>
        )}

        <p className="text-center text-xs text-[var(--muted)] pt-4">
          SansTrace does not guarantee undetectability. Use responsibly.
        </p>
      </main>
    </div>
  );
}
