import { render } from '@testing-library/react';
import { DexLogo } from './DexLogo';

describe('DexLogo', () => {
  it('renders with animation by default', () => {
    const { asFragment } = render(<DexLogo />);
    expect(asFragment()).toMatchSnapshot();
  });

  it('renders without animation when isAnimated is false', () => {
    const { asFragment } = render(<DexLogo isAnimated={false} />);
    expect(asFragment()).toMatchSnapshot();
  });

  it('renders at a custom size', () => {
    const { container } = render(<DexLogo size={48} />);
    const svg = container.querySelector('svg');
    expect(svg).toHaveAttribute('width', '48');
    expect(svg).toHaveAttribute('height', '48');
  });

  it('includes the blink style tag when animated', () => {
    const { container } = render(<DexLogo isAnimated={true} />);
    const styleTag = container.querySelector('style');
    expect(styleTag).not.toBeNull();
    expect(styleTag?.textContent).toContain('dex-blink');
  });

  it('does not include the blink style tag when not animated', () => {
    const { container } = render(<DexLogo isAnimated={false} />);
    expect(container.querySelector('style')).toBeNull();
  });
});
