/** The round score dial: green from 70, amber from 50, red below. */
export default function ScoreRing({ score, size = 72 }) {
  const value = Math.max(0, Math.min(100, score));
  const colour = value >= 70 ? "var(--color-good)" : value >= 50 ? "var(--color-warn)" : "var(--color-bad)";
  const circle = { cx: size / 2, cy: size / 2, r: size / 2 - 6, fill: "none", strokeWidth: 6 };
  return (
    <div role="img" aria-label={`Score ${Math.round(value)} out of 100`} className="relative flex-none" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90">
        <circle {...circle} stroke="rgb(255 255 255 / 0.08)" />
        {/* pathLength makes the circle 100 units long, so the score is the length to draw */}
        <circle {...circle} stroke={colour} strokeLinecap="round" pathLength={100} strokeDasharray={`${value} 100`} />
      </svg>
      <div className="absolute inset-0 grid place-content-center text-center leading-none">
        <span className="text-[21px] font-medium">{Math.round(value)}</span>
        <span className="mt-0.5 text-[9px] uppercase tracking-[.14em] text-ink-3">Score</span>
      </div>
    </div>
  );
}
