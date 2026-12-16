export const halloweenStyles = `
.dex-halloween-root {
  display: inline-block;
  vertical-align: middle;
}
.dex-halloween-artwork {
  display: block;
  width: 100%;
  height: 100%;
  transform-origin: 50% 55%;
}
/* Four-second decorative loops; the exported canvas provides motion padding.
   Sine easing: https://easings.co/#easeInOutSine */
.dex-halloween-root[data-animated='true'][data-variant='witch'] .dex-halloween-artwork {
  animation: witch-sway 4s cubic-bezier(0.37, 0, 0.63, 1) infinite;
}
.dex-halloween-root[data-animated='true'][data-variant='ghost'] .dex-halloween-artwork {
  animation: ghost-glide 4s linear infinite;
}
@keyframes witch-sway {
  0%,
  100% {
    transform: rotate(-2deg);
  }
  50% {
    transform: translateY(-2%) rotate(2deg);
  }
}
/* Sample a continuous elliptical path with matching loop endpoints. */
@keyframes ghost-glide {
  0% {
    transform: translate(0%, -6%) rotate(0deg);
  }
  6.25% {
    transform: translate(1.531%, -5.543%) rotate(0.459deg);
  }
  12.5% {
    transform: translate(2.828%, -4.243%) rotate(0.849deg);
  }
  18.75% {
    transform: translate(3.696%, -2.296%) rotate(1.109deg);
  }
  25% {
    transform: translate(4%, -0%) rotate(1.2deg);
  }
  31.25% {
    transform: translate(3.696%, 2.296%) rotate(1.109deg);
  }
  37.5% {
    transform: translate(2.828%, 4.243%) rotate(0.849deg);
  }
  43.75% {
    transform: translate(1.531%, 5.543%) rotate(0.459deg);
  }
  50% {
    transform: translate(0%, 6%) rotate(0deg);
  }
  56.25% {
    transform: translate(-1.531%, 5.543%) rotate(-0.459deg);
  }
  62.5% {
    transform: translate(-2.828%, 4.243%) rotate(-0.849deg);
  }
  68.75% {
    transform: translate(-3.696%, 2.296%) rotate(-1.109deg);
  }
  75% {
    transform: translate(-4%, 0%) rotate(-1.2deg);
  }
  81.25% {
    transform: translate(-3.696%, -2.296%) rotate(-1.109deg);
  }
  87.5% {
    transform: translate(-2.828%, -4.243%) rotate(-0.849deg);
  }
  93.75% {
    transform: translate(-1.531%, -5.543%) rotate(-0.459deg);
  }
  100% {
    transform: translate(-0%, -6%) rotate(-0deg);
  }
}
@media (prefers-reduced-motion: reduce) {
  .dex-halloween-root[data-animated='true'][data-variant] .dex-halloween-artwork {
    animation: none;
  }
}
`;
