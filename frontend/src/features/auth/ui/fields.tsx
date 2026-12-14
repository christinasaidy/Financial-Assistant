/** The two fields that create account and password reset share. */
import type { ComponentRef, Ref } from 'react';
import { StyleSheet, View, type TextInput, type TextInputProps } from 'react-native';

import { AppText, TextField } from '@/shared/ui';

import { MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH } from '../domain/validation';
import { passwordHint } from './authMessages';

/** iOS's strong-password suggestion: Entra's lengths, and the kinds of character it likes to see. */
const PASSWORD_RULES = `minlength: ${MIN_PASSWORD_LENGTH}; maxlength: ${MAX_PASSWORD_LENGTH}; required: lower; required: upper; required: digit;`;

type NewPasswordProps = {
  ref?: Ref<ComponentRef<typeof TextInput>>;
  label: string;
  value: string;
  onChangeText: (value: string) => void;
  error: string | null;
  returnKeyType: TextInputProps['returnKeyType'];
  onSubmitEditing: () => void;
  onBlur?: () => void;
  /** Keeps the keyboard up when the return key moves on to the next field. */
  submitBehavior?: TextInputProps['submitBehavior'];
  /** The rules under the line; the confirmation field leaves them out. */
  hint?: boolean;
};

/**
 * A password being chosen, or typed again to confirm it. The hint sits under the line like a field's message, and
 * gives way to the message. Both are "new password" to iOS, so its suggested password fills both.
 */
export function NewPasswordField({ error, hint = true, ...props }: NewPasswordProps) {
  return (
    <View style={styles.password}>
      <TextField
        {...props}
        error={error}
        accessibilityHint={hint ? passwordHint : undefined}
        password
        textContentType="newPassword"
        passwordRules={PASSWORD_RULES}
        autoComplete="new-password"
        autoCapitalize="none"
        autoCorrect={false}
        spellCheck={false}
      />
      {error || !hint ? null : (
        <AppText size={13} color="formSoft" importantForAccessibility="no" accessibilityElementsHidden>
          {passwordHint}
        </AppText>
      )}
    </View>
  );
}

type CodeProps = {
  value: string;
  /** How many characters the emailed code has. */
  length: number;
  onChangeText: (value: string) => void;
  error: string | null;
  onSubmit: () => void;
};

/** The code from the email. */
export function CodeField({ value, length, onChangeText, error, onSubmit }: CodeProps) {
  return (
    <TextField
      label="Code"
      value={value}
      onChangeText={onChangeText}
      error={error}
      keyboardType="number-pad"
      textContentType="oneTimeCode"
      autoComplete="one-time-code"
      maxLength={length}
      returnKeyType="go"
      onSubmitEditing={onSubmit}
    />
  );
}

const styles = StyleSheet.create({
  password: { gap: 6 },
});
