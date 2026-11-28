import { router } from 'expo-router';
import { useEffect } from 'react';

/**
 * The sign-in link (…/auth) can also arrive as a route (Android). The sign-in that is waiting for the link
 * does the work; this only steps back to where the person was.
 */
export default function AuthReturnRoute() {
  useEffect(() => {
    if (router.canGoBack()) router.back();
    else router.replace('/');
  }, []);
  return null;
}
