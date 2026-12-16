import { render, screen, fireEvent } from '@testing-library/react';
import { Tooltip } from './Tooltip';

beforeEach(() => {
  HTMLElement.prototype.showPopover = jest.fn();
  HTMLElement.prototype.hidePopover = jest.fn();
});

afterEach(() => {
  jest.restoreAllMocks();
});

const renderTooltip = (props?: Partial<Tooltip.Props>) =>
  render(
    <Tooltip label="Test label" {...props}>
      <button>Trigger</button>
    </Tooltip>
  );

describe('Tooltip', () => {
  it('should match snapshot', () => {
    const { container } = renderTooltip();
    expect(container).toMatchSnapshot();
  });

  it('renders the trigger child', () => {
    renderTooltip();
    expect(screen.getByRole('button', { name: 'Trigger' })).toBeInTheDocument();
  });

  it('renders the popover element with the label', () => {
    renderTooltip({ label: 'My tooltip' });
    expect(screen.getByText('My tooltip')).toBeInTheDocument();
  });

  it('calls showPopover on mouseenter', () => {
    renderTooltip();
    fireEvent.mouseEnter(screen.getByRole('button', { name: 'Trigger' }));
    expect(HTMLElement.prototype.showPopover).toHaveBeenCalledTimes(1);
  });

  it('calls hidePopover on mouseleave', () => {
    renderTooltip();
    fireEvent.mouseLeave(screen.getByRole('button', { name: 'Trigger' }));
    expect(HTMLElement.prototype.hidePopover).toHaveBeenCalledTimes(1);
  });

  it('sets data-position to "bottom" by default', () => {
    renderTooltip();
    const popover = document.querySelector('[data-position]');
    expect(popover).toHaveAttribute('data-position', 'bottom');
  });

  it('sets data-position to the given position prop', () => {
    renderTooltip({ position: 'right' });
    const popover = document.querySelector('[data-position]');
    expect(popover).toHaveAttribute('data-position', 'right');
  });

  it('sets data-arrow when hasArrow is true', () => {
    renderTooltip({ hasArrow: true });
    const popover = document.querySelector('[data-position]');
    expect(popover).toHaveAttribute('data-arrow');
  });

  it('does not set data-arrow when hasArrow is false', () => {
    renderTooltip({ hasArrow: false });
    const popover = document.querySelector('[data-position]');
    expect(popover).not.toHaveAttribute('data-arrow');
  });

  it('sets popover="manual" on the popover element', () => {
    renderTooltip();
    const popover = document.querySelector('[data-position]');
    expect(popover).toHaveAttribute('popover', 'manual');
  });
});
