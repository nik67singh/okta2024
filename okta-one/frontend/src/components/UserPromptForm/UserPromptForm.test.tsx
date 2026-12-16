import { render } from '@testing-library/react';
import { UserPromptForm } from './UserPromptForm';

const onSubmitHandler: PromptHandler = (prompt, form) => {
  alert(prompt);
  form.reset();
};

describe('UserPromptForm', () => {
  it('should match snapshot', () => {
    const { asFragment } = render(
      <UserPromptForm onSubmit={onSubmitHandler} />
    );
    expect(asFragment()).toMatchSnapshot();
  });
});
