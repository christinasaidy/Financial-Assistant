import { useRef, useState } from 'react';
import { AccessibilityInfo } from 'react-native';

import { messageForError } from './authMessages';
import { AuthScreenLayout } from './AuthScreenLayout';
import { useSession } from './SessionProvider';
import { useSignedOutAgain } from './useSignedOutAgain';

/**
 * Sign in (design/screens/02-sign-in.png, D054): one button that opens Microsoft's page, where people sign
 * in or create an account. Once signed in, the session moves to the tabs by itself (app/_layout.tsx).
 */
export function SignInScreen() {
  const { signIn } = useSession();
  const [formError, setFormError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const submitting = useRef(false);

  function ready() {
    submitting.current = false;
    setBusy(false);
  }

  useSignedOutAgain(ready);

  async function submit() {
    if (submitting.current) return;
    submitting.current = true;
    setBusy(true);
    setFormError(null);
    try {
      await signIn();
      // Signed in: this screen is about to be replaced by the tabs, so it stays busy until then.
    } catch (error) {
      const message = messageForError(error);
      setFormError(message);
      if (message) AccessibilityInfo.announceForAccessibility(message);
      ready();
    }
  }

  return (
    <AuthScreenLayout
      eyebrow="Sign in"
      heading="Let’s flatten these out."
      sentence="Welcome back. Your receipts are where you left them."
      formError={formError}
      submitLabel="Continue"
      onSubmit={() => void submit()}
      busy={busy}
    />
  );
}
