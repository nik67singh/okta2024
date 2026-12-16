import React from 'react';
import { render, screen } from '@testing-library/react';
import { CacheProvider } from '@emotion/react';
import createCache from '@emotion/cache';
import { ThemeProvider, createTheme } from '@mui/material/styles';
import { HitlActionBar, HitlActionButtonConfig } from './HitlActionBar';

const theme = createTheme();

function renderWithProviders(ui: React.ReactElement) {
  const cache = createCache({ key: 'css' });

  return render(
    <CacheProvider value={cache}>
      <ThemeProvider theme={theme}>{ui}</ThemeProvider>
    </CacheProvider>
  );
}

describe('HitlActionBar', () => {
  it('renders confirmation actions with floating cancel and primary submit', () => {
    const buttons: HitlActionButtonConfig[] = [
      {
        key: 'cancel',
        label: 'Cancel',
        variant: 'floating',
        onClick: jest.fn(),
      },
      {
        key: 'submit',
        label: 'Submit',
        variant: 'primary',
        onClick: jest.fn(),
      },
    ];

    renderWithProviders(
      <HitlActionBar buttons={buttons} captionText="Review first" />
    );

    expect(screen.getByRole('button', { name: 'Cancel' }).className).toContain(
      'MuiButton-floating'
    );
    expect(screen.getByRole('button', { name: 'Submit' }).className).toContain(
      'MuiButton-primary'
    );
  });

  it('renders editable actions with secondary cancel and continue buttons', () => {
    const buttons: HitlActionButtonConfig[] = [
      {
        key: 'cancel',
        label: 'Cancel',
        variant: 'secondary',
        onClick: jest.fn(),
      },
      {
        key: 'continue',
        label: 'Continue',
        variant: 'secondary',
        onClick: jest.fn(),
      },
    ];

    renderWithProviders(<HitlActionBar buttons={buttons} />);

    expect(screen.getByRole('button', { name: 'Cancel' }).className).toContain(
      'MuiButton-secondary'
    );
    expect(
      screen.getByRole('button', { name: 'Continue' }).className
    ).toContain('MuiButton-secondary');
  });
});
