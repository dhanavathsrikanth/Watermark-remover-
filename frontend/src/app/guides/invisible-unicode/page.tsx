import Link from "next/link";

export default function GuideInvisible() {
  return (
    <main className="max-w-2xl mx-auto px-4 py-12 space-y-6">
      <Link href="/guides" className="text-sm text-[var(--accent)]">← Guides</Link>
      <h1 className="text-3xl font-bold tracking-tight">Find invisible Unicode characters</h1>
      <div className="space-y-4 text-[15px] leading-relaxed">
        <p>
          Digital text is a sequence of Unicode code points. Some control joining, direction,
          spacing, or line breaking without drawing a visible glyph — for example U+200B
          (zero-width space), U+200C/U+200D (non-joiner / joiner), U+FEFF (BOM), and
          bidirectional controls (U+202A–U+202E, isolates).
        </p>
        <p>
          Use the <strong>Inspect</strong> tab on the tool to list positions and code points
          without modifying your text. Clean only after you understand which characters are
          intentional (especially in multilingual or emoji text).
        </p>
      </div>
    </main>
  );
}
