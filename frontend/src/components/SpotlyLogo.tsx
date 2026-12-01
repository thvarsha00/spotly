type SpotlyLogoProps = {
  size?: 'sm' | 'md'
}

export default function SpotlyLogo({ size = 'md' }: SpotlyLogoProps) {
  const compact = size === 'sm'

  return (
    <span className="inline-flex items-center gap-2.5 select-none">
      <svg
        viewBox="0 0 44 44"
        className={compact ? 'h-8 w-8 shrink-0' : 'h-9 w-9 shrink-0'}
        role="img"
        aria-label="Spotly symbol"
        xmlns="http://www.w3.org/2000/svg"
      >
        <rect
          x="1"
          y="1"
          width="42"
          height="42"
          rx="10"
          fill="#D7FF00"
        />
        <path
          d="M30 13H19a7 7 0 0 0 0 14h6a4 4 0 0 1 0 8H14"
          fill="none"
          stroke="#050505"
          strokeWidth="4.2"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <circle cx="32" cy="10" r="2.2" fill="#F000A8" />
      </svg>

      <span
        className={`font-editorial tracking-[0.04em] text-[#F7F7F4] ${
          compact ? 'text-2xl' : 'text-[30px]'
        }`}
        style={{ lineHeight: 1 }}
      >
        SPOTLY<span className="text-[#D7FF00]">.</span>
      </span>
    </span>
  )
}
