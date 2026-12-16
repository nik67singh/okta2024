import { render } from '@testing-library/react';
import { Spider } from './Spider';

it('applies size and color', () => {
  const { container } = render(<Spider size={56} color="#654477" />);
  const svg = container.querySelector('svg')!;
  expect(svg).toHaveAttribute('width', '56');
  expect(svg).toHaveAttribute('height', '56');
  expect(svg.querySelector('ellipse')).toHaveAttribute('cx');
  expect(container.querySelector('[fill="#654477"]')).toBeInTheDocument();
  expect(container.querySelector('[stroke="#654477"]')).toBeInTheDocument();
});
