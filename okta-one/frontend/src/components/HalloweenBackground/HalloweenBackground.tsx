import { Cobweb } from '@/components/Cobweb';
import { Spider } from '@/components/Spider';
import { spiderKeyframes } from './HalloweenBackground.styles';

const spiders = [
  { x: 78, y: 34, size: 44, silkY: -232.93 },
  { x: 223, y: 86, size: 48, silkY: -232.29 },
  { x: 380, y: 48, size: 56, silkY: -231 },
  { x: 544.5, y: 96, size: 43, silkY: -233.09, color: '#654477' },
  { x: 690.5, y: 30, size: 39, silkY: -233.73 },
];

export interface HalloweenBackgroundProps {
  isAnimated?: boolean;
}

/** Decorative, transparent spider block from Figma 4059:6363. */
export function HalloweenBackground({
  isAnimated = true,
}: HalloweenBackgroundProps) {
  return (
    <svg
      className="halloween-background"
      data-animated={isAnimated}
      viewBox="0 0 800 160"
      width="800"
      height="160"
      aria-hidden="true"
      focusable="false"
      style={{
        display: 'block',
        width: '100%',
        maxWidth: 800,
        height: 'auto',
        overflow: 'hidden',
        borderRadius: 12,
        pointerEvents: 'none',
      }}
    >
      <style>{spiderKeyframes}</style>
      <Cobweb />
      <g transform="translate(688 0)">
        <Cobweb flipX />
      </g>
      {spiders.map(({ x, y, size, silkY, color }, i) => (
        <g key={i} transform={`translate(${x} ${y})`}>
          <g className={`halloween-spider-${i}`}>
            <rect
              x={(size - 1) / 2}
              y={silkY}
              width="1"
              height="240"
              fill="#95849f"
            />
            <Spider size={size} color={color} />
          </g>
        </g>
      ))}
    </svg>
  );
}
