export interface SpiderProps {
  /** Rendered width and height in px. */
  size?: number;
  /** Fill for the body and legs. */
  color?: string;
}

/** Friendly spider (Figma 4059:6363). Scales uniformly from a 44px artboard. */
export function Spider({ size = 44, color = '#302338' }: SpiderProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 44 44"
      fill="none"
      aria-hidden="true"
      focusable="false"
    >
      <g
        stroke={color}
        strokeWidth="2.35714"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        <path d="M16.5003 16.4996L10.2146 12.571L7.85742 6.2853M14.9289 20.4282L6.28599 18.071L3.14314 12.571M14.9289 25.1424L6.28599 26.7139L3.14314 32.2139M17.286 28.2853L11.0003 33.7853L10.2146 40.071" />
        <path d="M27.5003 16.4996L33.786 12.571L36.1431 6.2853M29.0717 20.4282L37.7146 18.071L40.8574 12.571M29.0717 25.1424L37.7146 26.7139L40.8574 32.2139M26.7146 28.2853L33.0003 33.7853L33.786 40.071" />
      </g>
      <g fill={color}>
        <ellipse cx="22" cy="17.2857" rx="7.85714" ry="10.2143" />
        <ellipse cx="22" cy="25.9286" rx="9.42857" ry="8.64286" />
      </g>
      <g fill="#FFFAF0">
        <ellipse cx="18.8573" cy="25.9283" rx="2.5929" ry="3.4572" />
        <ellipse cx="25.143" cy="25.9283" rx="2.5929" ry="3.4572" />
      </g>
      <g fill="#211D29">
        <ellipse cx="19.4856" cy="27.0287" rx="1.1785" ry="1.7286" />
        <ellipse cx="25.7713" cy="27.0287" rx="1.1785" ry="1.7286" />
      </g>
      <path
        d="M19.6429 31.4286C21.2143 32.4762 22.7857 32.4762 24.3571 31.4286"
        stroke="#FFFAF0"
        strokeWidth="1.02143"
        strokeLinecap="round"
      />
    </svg>
  );
}
