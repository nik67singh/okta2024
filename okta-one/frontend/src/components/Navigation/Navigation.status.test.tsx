import { render, screen } from '@testing-library/react';
import { Navigation } from './Navigation';
import { SHARED_PROPS } from './data.mock';

/**
 * Guard tests for the per-thread title loading state in the sidebar.
 *
 * A recent whose `status` is `pending` must render the shimmer placeholder
 * ("Loading title…") instead of its (not-yet-generated) title, and a `ready`
 * thread must render its real title. This is driven off the persisted status
 * on each recent — not an ephemeral "currently creating" id.
 *
 * Written before the fix (TDD): against the un-patched Navigation the pending
 * case fails because the component renders the raw label and only shows the
 * placeholder for a single ephemeral `pendingTitleThreadId` prop.
 */
const PENDING_LABEL = 'Loading title\u2026';

describe('Navigation — per-thread title status', () => {
  it('renders the shimmer placeholder for a thread whose title is pending', () => {
    render(
      <Navigation
        {...SHARED_PROPS}
        isLoading={false}
        recents={[{ id: 't1', label: 'Pip Install Error', status: 'pending' }]}
      />
    );

    expect(screen.getByText(PENDING_LABEL)).toBeInTheDocument();
    expect(screen.queryByText('Pip Install Error')).not.toBeInTheDocument();
  });

  it('renders the real title for a ready thread', () => {
    render(
      <Navigation
        {...SHARED_PROPS}
        isLoading={false}
        recents={[{ id: 't1', label: 'Pip Install Error', status: 'ready' }]}
      />
    );

    expect(screen.getAllByText('Pip Install Error')[0]).toBeInTheDocument();
    expect(screen.queryByText(PENDING_LABEL)).not.toBeInTheDocument();
  });
});
