import Link from "next/link";

const guides = [
  {
    slug: "ai-watermarks",
    title: "AI text watermarks and rewriting",
    desc: "How statistical watermarks (SynthID-Text family) work, and what constrained rewriting can and cannot do.",
  },
  {
    slug: "invisible-unicode",
    title: "Find invisible Unicode characters",
    desc: "Zero-width spaces, joiners, bidi controls, and how to inspect them safely.",
  },
  {
    slug: "clean-without-rewrite",
    title: "Clean Unicode without rewriting",
    desc: "Deterministic normalization that preserves your wording and meaning.",
  },
];

export default function GuidesPage() {
  return (
    <main className="max-w-3xl mx-auto px-4 py-12 space-y-8">
      <div>
        <h1 className="text-3xl font-bold tracking-tight">Guides</h1>
        <p className="text-[var(--muted)] mt-2">
          Understand the layer beneath the words — without the mystery.
        </p>
      </div>

      <div className="space-y-4">
        {guides.map((g) => (
          <Link
            key={g.slug}
            href={`/guides/${g.slug}`}
            className="block bg-[var(--card)] border border-[var(--border)] rounded-xl p-5 hover:border-[var(--accent)] transition"
          >
            <h2 className="font-semibold text-[var(--ink)]">{g.title}</h2>
            <p className="text-sm text-[var(--muted)] mt-1">{g.desc}</p>
          </Link>
        ))}
      </div>
    </main>
  );
}
