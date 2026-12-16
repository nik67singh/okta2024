'use client';
import type { DexLogo } from './DexLogo';
import { halloweenStyles } from './HalloweenDexLogo.styles';
import { PumpkinDexLogo } from './PumpkinDexLogo';
import { GhostDexArtwork } from './GhostDexArtwork';
import { PumpkinDexArtwork } from './PumpkinDexArtwork';
import { WitchDexArtwork } from './WitchDexArtwork';
import {
  halloweenArtworkScale,
  normalizeHalloweenSize,
} from './HalloweenDexLogo.sizing';
const artwork = {
  ghost: GhostDexArtwork,
  pumpkin: PumpkinDexArtwork,
  witch: WitchDexArtwork,
};

type Props = Required<DexLogo.Props> & {
  variant: HalloweenDexCostume;
  normalizeSize?: boolean;
};
export function HalloweenDexLogo({
  variant,
  size,
  isAnimated,
  normalizeSize = normalizeHalloweenSize,
}: Props) {
  if (variant === 'pumpkin' && isAnimated) {
    return (
      <PumpkinDexLogo
        size={size}
        artworkScale={normalizeSize ? halloweenArtworkScale.pumpkinLayers : 1}
      />
    );
  }
  const Artwork = artwork[variant];
  return (
    <span
      className="dex-halloween-root"
      style={{
        width: size,
        height: size,
        transform: normalizeSize
          ? `scale(${halloweenArtworkScale.raster})`
          : undefined,
      }}
      data-animated={isAnimated}
      data-variant={variant}
    >
      <style>{halloweenStyles}</style>
      <Artwork className="dex-halloween-artwork" size={size} />
    </span>
  );
}
