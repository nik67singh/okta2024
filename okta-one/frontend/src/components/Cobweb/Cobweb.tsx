export interface CobwebProps {
  /** Mirror horizontally (e.g. for a top-right corner). */
  flipX?: boolean;
  /** Mirror vertically (e.g. for a bottom corner). */
  flipY?: boolean;
  /** Rendered width in px; height keeps the 112:90 aspect ratio. */
  size?: number;
  /** Stroke color. */
  color?: string;
}

/** Corner cobweb (Figma 4059:6363). Drawn for the top-left corner. */
export function Cobweb({
  flipX = false,
  flipY = false,
  size = 112,
  color = '#C3B6D1',
}: CobwebProps) {
  return (
    <svg
      width={size}
      height={(size * 90) / 112}
      viewBox="0 0 112 90"
      fill="none"
      aria-hidden="true"
      focusable="false"
      style={{ display: 'block', overflow: 'visible' }}
    >
      <g
        opacity="0.5"
        transform={`translate(${flipX ? 112 : 0} ${flipY ? 90 : 0}) scale(${flipX ? -1 : 1} ${flipY ? -1 : 1})`}
      >
        <path
          d="M6.90909 88.3636L2 2.98023e-07L106.727 16.3636M2 2.98023e-07L86.2727 57.2727M2 2.98023e-07L43.7273 86.7273M6.09091 20.4545C10.4545 17.1818 15.3636 14.4545 20.8182 12.2727C21.9091 8.45455 23.5455 5.72727 25.7273 4.09091M6.09091 40.0909C12.0909 33.5455 20 30 29.8182 29.4545C33.0909 21.2727 38.8182 13.9091 47 7.36364M6.90909 63C17.8182 52.6364 29.5455 46.6364 42.0909 45C49.7273 31.3636 59.5455 20.1818 71.5455 11.4545M7.72727 86.7273C22.4545 73.6364 38.2727 66 55.1818 63.8182C66.0909 45.2727 80 29.1818 96.9091 15.5455"
          stroke={color}
          strokeWidth="0.818182"
        />
      </g>
    </svg>
  );
}
