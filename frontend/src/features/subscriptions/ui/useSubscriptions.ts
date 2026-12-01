import { useFocusEffect } from 'expo-router';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

import { getContainer } from '@/container';

import type { SubscriptionsService } from '../application/subscriptionsService';
import { SubscriptionsError, type SubscriptionList } from '../domain';

export type Loadable<T> = { status: 'loading' } | { status: 'failed'; error: SubscriptionsError } | { status: 'loaded'; data: T };

/** The app's SubscriptionsService from the container, unless a test passes one. */
export function useSubscriptionsService(service?: SubscriptionsService): SubscriptionsService {
  return useMemo(() => service ?? getContainer().subscriptions, [service]);
}

function asError(error: unknown): SubscriptionsError {
  return error instanceof SubscriptionsError ? error : new SubscriptionsError('unexpected', String(error));
}

/** The subscriptions, loaded whenever the screen comes into view (after the form, or a question answered). */
export function useSubscriptionList(service: SubscriptionsService) {
  const [state, setState] = useState<Loadable<SubscriptionList>>({ status: 'loading' });
  const mounted = useRef(true);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  const load = useCallback(async () => {
    try {
      const data = await service.load();
      if (mounted.current) setState({ status: 'loaded', data });
    } catch (error) {
      if (mounted.current) setState({ status: 'failed', error: asError(error) });
    }
  }, [service]);

  useFocusEffect(
    useCallback(() => {
      void load();
    }, [load]),
  );

  return {
    state,
    retry: () => {
      setState({ status: 'loading' });
      void load();
    },
  };
}
