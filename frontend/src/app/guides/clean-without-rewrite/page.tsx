import Link from "next/link";

export default function GuideClean() {
  return (
    <main className="max-w-2xl mx-auto px-4 py-12 space-y-6">
      <Link href="/guides" className="text-sm text-[var(--accent)]">← Guides</Link>
      <h1 className="text-3xl font-bold tracking-tight">Clean Unicode without rewriting</h1>
      <div className="space-y-4 text-[15px] leading-relaxed">
        <p>
          Unicode cleaning changes the technical representation of text according to deterministic
          rules. It does not change your words or meaning the way contextual rewriting does.
        </p>
        <p>
          Use the <strong>Clean</strong> tab when wording is already correct but pasted content
          contains odd spaces, hidden controls, or formatting residue. Review the output —
          especially for Arabic, Indic scripts, emoji sequences, and source code.
        </p>
      </div>
    </main>
  );
}
