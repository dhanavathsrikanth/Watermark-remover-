import Link from "next/link";

export default function GuideWatermarks() {
  return (
    <main className="max-w-2xl mx-auto px-4 py-12 space-y-6">
      <Link href="/guides" className="text-sm text-[var(--accent)]">← Guides</Link>
      <h1 className="text-3xl font-bold tracking-tight">AI text watermarks and rewriting</h1>
      <div className="space-y-4 text-[15px] leading-relaxed text-[var(--ink)]">
        <p>
          Modern provider watermarks (e.g. SynthID-Text used by Gemini and adapted by Claude)
          embed a statistical pattern in <em>which tokens are chosen</em>, not in hidden characters.
          Detection requires the provider’s secret key.
        </p>
        <p>
          Constrained rewriting changes vocabulary and sentence structure while trying to keep
          facts and meaning intact. A complete rewrite that replaces most word choices can strongly
          degrade the signal; light edits usually do not.
        </p>
        <p>
          SansTrace shows similarity and token-change scores so you can judge the trade-off.
          It does not claim guaranteed removal of any private watermark.
        </p>
      </div>
    </main>
  );
}
