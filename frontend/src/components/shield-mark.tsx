/**
 * A navy shield with a gold rim, holding a ticked sheet: the app mark (top bars, sidebar, welcome page).
 * Gradient ids are prefixed with `id` so two shields on one page don't share them.
 */
export function ShieldMark({ id, className }: { id: string; className?: string }) {
  const face = `${id}-shield-face`;
  const rim = `${id}-shield-rim`;
  const gloss = `${id}-shield-gloss`;
  return (
    <svg viewBox="0 0 92 104" className={className} aria-hidden>
      <defs>
        <linearGradient id={rim} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#ecd49a" />
          <stop offset="0.5" stopColor="#c19a45" />
          <stop offset="1" stopColor="#7d5a17" />
        </linearGradient>
        <linearGradient id={face} x1="0.2" y1="0" x2="0.8" y2="1">
          <stop offset="0" stopColor="#36557f" />
          <stop offset="0.55" stopColor="#1f3a5f" />
          <stop offset="1" stopColor="#13243d" />
        </linearGradient>
        <linearGradient id={gloss} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="white" stopOpacity="0.22" />
          <stop offset="1" stopColor="white" stopOpacity="0" />
        </linearGradient>
      </defs>
      <path d="M46 2 86 16v32c0 26-17 44-40 54C23 92 6 74 6 48V16Z" fill={`url(#${rim})`} />
      <path d="M46 9 79 21v27c0 22-14 38-33 47C27 86 13 70 13 48V21Z" fill={`url(#${face})`} />
      <path d="M46 9 79 21v14C66 30 30 30 13 42V21Z" fill={`url(#${gloss})`} />
      <rect x="31" y="30" width="30" height="38" rx="4" fill="white" opacity="0.95" />
      <path d="M37 40h18M37 47h12" stroke="#b9c3d1" strokeWidth="3" strokeLinecap="round" />
      <circle cx="58" cy="66" r="12" fill="#0f6e68" stroke="white" strokeWidth="3" />
      <path d="m52.5 66 4 4 7.5-7.5" fill="none" stroke="white" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}
