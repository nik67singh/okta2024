import { render } from '@testing-library/react';
import { Cobweb } from './Cobweb';

const transform = (props = {}) =>
  render(<Cobweb {...props} />)
    .container.querySelector('g')!
    .getAttribute('transform');

it('flips on each axis around the artboard', () => {
  expect(transform()).toBe('translate(0 0) scale(1 1)');
  expect(transform({ flipX: true })).toBe('translate(112 0) scale(-1 1)');
  expect(transform({ flipY: true })).toBe('translate(0 90) scale(1 -1)');
  expect(transform({ flipX: true, flipY: true })).toBe(
    'translate(112 90) scale(-1 -1)'
  );
});

it('keeps the aspect ratio and applies color', () => {
  const { container } = render(<Cobweb size={224} color="#fff" />);
  const svg = container.querySelector('svg')!;
  expect(svg).toHaveAttribute('width', '224');
  expect(svg).toHaveAttribute('height', '180');
  expect(container.querySelector('path')).toHaveAttribute('stroke', '#fff');
});
