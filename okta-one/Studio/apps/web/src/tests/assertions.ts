/**
 * Test Assertions - Simple Helpers
 *
 * Minimal assertion helpers. Prefer direct RTL queries in tests:
 * - expect(screen.getByText('text')).toBeInTheDocument()
 * - expect(screen.getByRole('button')).toBeDisabled()
 */

import { screen } from "@testing-library/react";

/** Assert element is visible */
export const assertVisible = (text: RegExp | string) =>
  expect(screen.getByText(text)).toBeVisible();

/** Assert element is hidden */
export const assertHidden = (text: RegExp | string) =>
  expect(screen.queryByText(text)).not.toBeInTheDocument();

/** Assert button is disabled */
export const assertDisabled = (name: RegExp | string) =>
  expect(screen.getByRole("button", { name })).toBeDisabled();

/** Assert button is enabled */
export const assertEnabled = (name: RegExp | string) =>
  expect(screen.getByRole("button", { name })).toBeEnabled();

/** Assert error message appears */
export const assertError = (message: RegExp | string) =>
  expect(screen.getByText(message)).toBeInTheDocument();

/** Assert success message appears */
export const assertSuccess = (message: RegExp | string) =>
  expect(screen.getByText(message)).toBeInTheDocument();

/** Assert loading state visible */
export const assertLoading = () =>
  expect(screen.getByRole("status")).toBeInTheDocument();
