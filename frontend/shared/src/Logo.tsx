/**
 * Reporter mark: a page with a folded corner whose lower edge becomes a speech bubble.
 * An HR question, answered from the written record. Fixed colours so it reads on the
 * warm-blue nav band, on beige paper and in dark mode alike.
 */
export function Logo({ size = 32, title }: { size?: number; title?: string }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 32 32"
      role={title ? "img" : undefined}
      aria-hidden={title ? undefined : true}
      className="logo"
    >
      {title && <title>{title}</title>}
      <rect width="32" height="32" rx="8" fill="#2f5596" />
      <path
        d="M9.5 7h9.2L24 12.3V20.5a1.5 1.5 0 0 1-1.5 1.5H14.2L9.9 25.4a.4.4 0 0 1-.65-.32V22H9.5A1.5 1.5 0 0 1 8 20.5v-12A1.5 1.5 0 0 1 9.5 7Z"
        fill="#f6eedf"
      />
      <path d="M18.7 7v3.8a1.5 1.5 0 0 0 1.5 1.5H24Z" fill="#e8893f" />
      <path d="M11.5 12.5h4.6M11.5 15.6h8.5M11.5 18.7h6.2" stroke="#1f3a6b" strokeWidth="1.7" strokeLinecap="round" />
    </svg>
  );
}
