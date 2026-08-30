export default function AboutPage() {
  return (
    <main className="max-w-2xl mx-auto px-4 py-12 space-y-8">
      <h1 className="text-3xl font-bold tracking-tight">About SansTrace</h1>

      <div className="prose prose-stone dark:prose-invert text-[var(--ink)] space-y-4 text-[15px] leading-relaxed">
        <p>
          SansTrace is a privacy-first text toolkit. It removes common invisible tracking
          characters and applies constrained rewriting intended to reduce statistical patterns
          that some AI systems embed in generated text (including approaches similar to
          SynthID-Text).
        </p>
        <p>
          It does <strong>not</strong> guarantee that output will be undetectable by any current
          or future watermark detector or classifier. You remain responsible for complying with
          applicable laws, academic rules, platform terms, and disclosure obligations.
        </p>
        <h2 className="text-xl font-semibold pt-4">What we believe</h2>
        <ul className="list-disc pl-5 space-y-2">
          <li>Users should control their own text and see exactly what changed.</li>
          <li>Claims of “guaranteed watermark removal” are misleading.</li>
          <li>Privacy matters — we design for zero-retention and optional self-hosted paths.</li>
          <li>Transparency scores (similarity, token change) help you decide quality vs. dispersion.</li>
        </ul>
        <h2 className="text-xl font-semibold pt-4">Stack (MVP)</h2>
        <p>
          FastAPI backend · constrained LLM rewrite · comprehensive Unicode cleaner · Next.js
          frontend. Auth and billing are prepared for Supabase + Dodo Payments.
        </p>
      </div>
    </main>
  );
}
