import { FC } from 'react';
import { styles } from './UserPromptForm.styles';
import { Box } from '@okta/odyssey-react-mui';
import { UserInput } from '../UserInput/UserInput';
import { LegalFooter } from '../LegalFooter';

export namespace UserPromptForm {
  export interface Props {
    onSubmit: PromptHandler;
    disabled?: boolean;
  }
}

export const UserPromptForm: FC<UserPromptForm.Props> = ({
  onSubmit,
  disabled,
}) => (
  <Box sx={styles.root}>
    <UserInput
      placeholder="Ask anything across IT, People, Travel, Expense…"
      disabled={disabled}
      onSubmit={onSubmit}
    />
    <LegalFooter />
  </Box>
);
