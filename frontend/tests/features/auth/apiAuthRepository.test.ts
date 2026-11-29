import { ApiAuthRepository } from '@/features/auth/data/apiAuthRepository';
import { createHttpClient } from '@/shared/api/httpClient';

import { fetchMock } from '../../fetchMock';

function repository(reply: Parameters<typeof fetchMock>[0]) {
  const mock = fetchMock(reply);
  const onUnauthorized = jest.fn();
  const http = createHttpClient({ baseUrl: 'http://192.0.2.71:8000', getToken: () => 'other', onUnauthorized, fetchFn: mock.fetchFn });
  return { repository: new ApiAuthRepository(http), onUnauthorized, mock };
}

describe('ApiAuthRepository', () => {
  it('reads the account the token belongs to', async () => {
    const body = { id: 7, email: 'a@b.com', first_name: 'Sam', surname: 'Haddad', gender: 'male' };
    await expect(repository({ status: 200, body }).repository.currentUser('jwt')).resolves.toEqual({
      id: 7,
      email: 'a@b.com',
      firstName: 'Sam',
      surname: 'Haddad',
      gender: 'male',
      deletesSignIn: false,
    });
  });

  it('reads whether deleting the account also deletes the Microsoft sign-in', async () => {
    const body = { id: 7, deletes_sign_in: true };
    await expect(repository({ status: 200, body }).repository.currentUser('jwt')).resolves.toMatchObject({ deletesSignIn: true });
  });

  it('reads an account with an empty profile', async () => {
    const body = { id: 7, email: null, first_name: null, surname: null, gender: null };
    await expect(repository({ status: 200, body }).repository.currentUser('jwt')).resolves.toEqual({
      id: 7,
      email: null,
      firstName: null,
      surname: null,
      gender: null,
      deletesSignIn: false,
    });
  });

  it.each([
    [401, 'session-expired'],
    [503, 'unexpected'],
    [500, 'unexpected'],
  ])('turns HTTP %i into %s, without touching the session itself', async (status, code) => {
    const { repository: auth, onUnauthorized } = repository({ status, body: { detail: 'no' } });
    await expect(auth.currentUser('jwt')).rejects.toMatchObject({ code });
    expect(onUnauthorized).not.toHaveBeenCalled();
  });

  it('reports an unreachable backend as network', async () => {
    await expect(repository({ networkError: 'down' }).repository.currentUser('jwt')).rejects.toMatchObject({ code: 'network' });
  });

  it("deletes the signed-in account with the session's token", async () => {
    const { repository: auth, mock } = repository({ status: 204 });
    await expect(auth.deleteAccount()).resolves.toBeUndefined();
    expect(mock.requests).toMatchObject([
      { method: 'DELETE', url: 'http://192.0.2.71:8000/auth/me', headers: { Authorization: 'Bearer other' } },
    ]);
  });

  it('lets the session refresh a rejected token before giving up on a delete', async () => {
    const { repository: auth, onUnauthorized } = repository({ status: 401, body: { detail: 'no' } });
    await expect(auth.deleteAccount()).rejects.toMatchObject({ code: 'session-expired' });
    expect(onUnauthorized).toHaveBeenCalledWith('other', false);
  });

  it.each([
    [{ status: 503, body: { detail: 'no' } }, 'unexpected'],
    [{ networkError: 'down' }, 'network'],
  ])('reports a delete that failed (%p) as %s', async (reply, code) => {
    await expect(repository(reply).repository.deleteAccount()).rejects.toMatchObject({ code });
  });
});
