// The Vault's mark: a round vault door with its six-spoke handle.
export default function Logo({ className = 'h-8 w-8' }) {
  const spokes = [0, 60, 120, 180, 240, 300];
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden="true" focusable="false">
      <circle cx="16" cy="16" r="14.5" fill="none" stroke="currentColor" strokeWidth="2" />
      <circle cx="16" cy="16" r="10" fill="none" stroke="currentColor" strokeWidth="1" opacity="0.55" />
      {spokes.map((deg) => (
        <line
          key={deg}
          x1="16"
          y1="16"
          x2="16"
          y2="8.5"
          stroke="currentColor"
          strokeWidth="1.6"
          strokeLinecap="round"
          transform={`rotate(${deg} 16 16)`}
        />
      ))}
      <circle cx="16" cy="16" r="2.6" fill="currentColor" />
      <rect x="0.5" y="9" width="2.5" height="4" rx="0.8" fill="currentColor" />
      <rect x="0.5" y="19" width="2.5" height="4" rx="0.8" fill="currentColor" />
    </svg>
  );
}
