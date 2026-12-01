type SpotlyLogoProps = {
  size?: 'sm' | 'md'
}

export default function SpotlyLogo({ size = 'md' }: SpotlyLogoProps) {
  const compact = size === 'sm'

  return (
    <span className="inline-flex items-center gap-2.5">
      <svg
        viewBox="0 0 44 44"
        className={compact ? 'h-9 w-9 shrink-0' : 'h-10 w-10 shrink-0'}
        role="img"
        aria-label="Spotly symbol"
        xmlns="http://www.w3.org/2000/svg"
      >
        <rect
          x="1"
          y="1"
          width="42"
          height="42"
          rx="13"
          fill="#B8F25B"
        />
        <path
          d="M30 13H19a7 7 0 0 0 0 14h6a4 4 0 0 1 0 8H14"
          fill="none"
          stroke="#1A1A1A"
          strokeWidth="4"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <circle cx="32" cy="10" r="2" fill="#FF5A4E" />
      </svg>

      <span
        className={`font-extrabold tracking-[-1.2px] text-[#1A1A1A] ${
          compact ? 'text-xl' : 'text-[25px]'
        }`}
      >
        spotly<span className="text-[#B8F25B]">.</span>
      </span>
    </span>
  )
}
