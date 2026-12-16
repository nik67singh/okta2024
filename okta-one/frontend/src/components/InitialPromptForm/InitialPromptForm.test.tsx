import { render } from '@testing-library/react';
import { InitialPromptForm } from './InitialPromptForm';

const onSubmitHandler: PromptHandler = (prompt, form) => {
  alert(prompt);
  form.reset();
};

// Fix the time to 14:00 so the greeting ("Good afternoon") is deterministic
// across local and CI environments.
beforeAll(() => {
  jest.useFakeTimers();
  jest.setSystemTime(new Date('2024-01-01T14:00:00'));
});

afterAll(() => {
  jest.useRealTimers();
});

beforeEach(() => {
  global.fetch = jest.fn().mockResolvedValue({
    json: jest.fn().mockResolvedValue({}),
    ok: true,
    status: 200,
  } as unknown as Response);
});

afterEach(() => {
  jest.restoreAllMocks();
});

describe('InitialPromptForm', () => {
  it('should match snapshot', () => {
    const { asFragment } = render(
      <InitialPromptForm onSubmit={onSubmitHandler} />
    );
    expect(asFragment()).toMatchSnapshot();
  });
});
