/**
 * The Home screen with a fake Home backend and a fake signed-in session, inside expo-router's test router
 * (so the links and the reload on focus work as in the app), against design/screens/03 and 04.
 */
import { act, fireEvent, renderRouter, screen, waitFor, within } from 'expo-router/testing-library';
import { StyleSheet, Text } from 'react-native';

import { AuthService } from '@/features/auth/application/authService';
import { SessionProvider } from '@/features/auth/ui/SessionProvider';
import { HomeService } from '@/features/home/application/homeService';
import { HomeScreen } from '@/features/home/ui/HomeScreen';
import { categoryInk, colors } from '@/shared/theme';
import { RouterTabBar, ScanHintProvider, appTabs } from '@/shared/ui';

import { christina, FakeAuthRepository, FakeIdentityProvider, FakeTokenStore, session } from '../auth/fakes';
import { FakeNotificationsRepository, FakeSubscriptionsRepository, MONDAY, notification, notificationsService, subscriptionsService } from '../subscriptions/fakes';
import { abouRami, emptyMonth, FakeHomeRepository, listing, november, november22, septemberReceipt, spinneys, zaatar } from './fakes';

jest.setTimeout(30_000);

function flat(style: unknown) {
  return StyleSheet.flatten(style as never) as Record<string, unknown>;
}

function signedIn(firstName: string | null = 'Christina') {
  const repository = new FakeAuthRepository();
  const tokens = new FakeTokenStore();
  const user = { ...christina, firstName };
  repository.user = user;
  tokens.saved = session({ user });
  return new AuthService(new FakeIdentityProvider(), repository, tokens);
}

/** No subscriptions and no notifications unless a test gives some, so the older tests see Home as before D065. */
function noSubscriptions() {
  const repository = new FakeSubscriptionsRepository();
  repository.items = [];
  return repository;
}

async function renderHome(home: FakeHomeRepository, auth = signedIn(), subs = noSubscriptions(), notes = new FakeNotificationsRepository()) {
  const service = new HomeService(home);
  const subscriptions = subscriptionsService(subs).service;
  const notifications = notificationsService(notes).service;
  const Home = () => (
    <SessionProvider authService={auth}>
      <ScanHintProvider>
        <HomeScreen service={service} subscriptions={subscriptions} notifications={notifications} today={() => MONDAY} />
        <Ring />
      </ScanHintProvider>
    </SessionProvider>
  );
  return renderRouter(
    {
      index: Home,
      budgets: () => <Text>Budgets tab</Text>,
      receipts: () => <Text>Receipts tab</Text>,
      assistant: () => <Text>Assistant tab</Text>,
      settings: () => <Text>Settings screen</Text>,
      subscriptions: () => <Text>Subscriptions page</Text>,
      'subscription/[id]': () => <Text>A subscription page</Text>,
      'subscription-form': () => <Text>New subscription form</Text>,
      notifications: () => <Text>Notifications page</Text>,
      trends: () => <Text>Trends page</Text>,
    },
    { initialUrl: '/' },
  );
}

/** The real tab bar, which reads Home's request for the ring around Scan. */
function Ring() {
  const props = {
    state: { index: 0, routes: appTabs.map((tab) => ({ key: tab.route, name: tab.route })) },
    emitter: { emit: () => ({ defaultPrevented: false }) },
    navigateToTab: () => undefined,
    insets: { top: 0, bottom: 0, left: 0, right: 0 },
  } as unknown as Parameters<typeof RouterTabBar>[0];
  return <RouterTabBar {...props} />;
}

async function loaded() {
  await waitFor(() => expect(screen.getByTestId('invoice-total')).toBeTruthy());
}

describe('Home with a month of receipts (design/screens/03-home.png)', () => {
  it('shows the invoice: number, month, billed to, total and the combined line', async () => {
    const home = new FakeHomeRepository();
    home.receiptList = [spinneys, zaatar, septemberReceipt];
    await renderHome(home);
    await loaded();

    expect(screen.getByText('Invoice Nº 0003')).toBeTruthy();
    expect(screen.getByText('Nov 2026')).toBeTruthy();
    expect(screen.getByText('Billed to Christina')).toBeTruthy();
    expect(screen.getByTestId('invoice-total').props.children).toBe('$447.80');
    expect(flat(screen.getByTestId('invoice-total').props.style).color).toBe(colors.ink);
    expect(screen.getByText('$412.60 + 3,150,000 LBP')).toBeTruthy(); // the rate is under TOTAL since D071
    expect(screen.getByTestId('invoice-rate').props.children).toBe('1 $ = 89,500 LBP');
    expect(screen.getAllByText('$447.80')).toHaveLength(2);
    // Older months peek behind the invoice.
    const older = within(screen.getByTestId('older-months', { includeHiddenElements: true }));
    expect(older.getByText('Sep', { includeHiddenElements: true })).toBeTruthy();
    expect(older.getByText('Oct', { includeHiddenElements: true })).toBeTruthy();
  });

  it('fills the table: limits, spent, what is left, the over-budget row in red, and Everything else', async () => {
    await renderHome(new FakeHomeRepository());
    await loaded();

    expect(screen.getByText('Transport')).toBeTruthy();
    expect(screen.getByText('60')).toBeTruthy();
    expect(flat(screen.getByText('63.00').props.style).color).toBe(colors.red);
    expect(flat(screen.getByText('+3.00 over').props.style).color).toBe(colors.red);
    // Over the limit (D071): Transport's ink up to the limit (60 of 63.00), red for the 3.00 past it.
    expect(flat(screen.getByTestId('budget-bar-1').props.style)).toMatchObject({ width: '95.2%', backgroundColor: colors.inkTransport });
    expect(flat(screen.getByTestId('budget-over-1').props.style).backgroundColor).toBe(colors.red);
    expect(screen.queryByTestId('budget-over-2')).toBeNull();
    expect(screen.getByText('8.50 left')).toBeTruthy();
    // Each budget's bar is in its category's ink (D070); over budget is red whatever the ink.
    expect(flat(screen.getByTestId('budget-bar-2').props.style)).toMatchObject({ width: '89.4%', backgroundColor: colors[categoryInk('Eating out')] });
    expect(screen.getByText('63.60 left')).toBeTruthy();
    expect(screen.getByText('Everything else')).toBeTruthy();
    expect(screen.getByText('126.90')).toBeTruthy();
    // Christina's spelling (the design's "addeh sraft 3al akl" is wrong Arabizi).
    expect(screen.getByText('“adey sarafet 3al akel?”')).toBeTruthy();
  });

  it('lists the recent receipts with category, item count and dollars under pounds', async () => {
    await renderHome(new FakeHomeRepository());
    await loaded();
    expect(screen.getByText('Spinneys Achrafieh')).toBeTruthy();
    expect(screen.getByText('Groceries · 9 items')).toBeTruthy();
    expect(screen.getByText('$38.40')).toBeTruthy();
    expect(screen.getByText('450,000 LBP')).toBeTruthy();
    expect(screen.getByText('≈ $5.03')).toBeTruthy();
    expect(screen.getByText('Eating out · 2 items')).toBeTruthy();
  });

  it.each([
    ['the note', 'invoice-note', '/assistant'],
    ['See all', 'recent-see-all', '/receipts'],
    ['the account button', 'home-settings', '/settings'],
    ['the Trends button', 'home-trends', '/trends'],
  ])('opens a screen from %s', async (_what, testID, path) => {
    const router = await renderHome(new FakeHomeRepository());
    await loaded();
    await fireEvent.press(screen.getByTestId(testID));
    await waitFor(() => expect(router.getPathname()).toBe(path));
  });

  it('has a Trends button, labelled for VoiceOver, left of the account button (D097)', async () => {
    await renderHome(new FakeHomeRepository());
    await loaded();
    expect(screen.getByLabelText('Trends')).toBe(screen.getByTestId('home-trends'));
    expect(screen.getByTestId('home-trends').props.accessibilityRole).toBe('button');
    expect(screen.getByTestId('line-icon-trends', { includeHiddenElements: true })).toBeTruthy();
    const buttons = screen.getAllByRole('button').map((button) => button.props.testID);
    expect(buttons.indexOf('home-trends')).toBeGreaterThanOrEqual(0);
    expect(buttons.indexOf('home-trends')).toBe(buttons.indexOf('home-settings') - 1);
  });

  it('does not ring Scan', async () => {
    await renderHome(new FakeHomeRepository());
    await loaded();
    expect(screen.queryByTestId('scan-ring')).toBeNull();
  });
});

describe('Home before anything (design/screens/04-home-empty.png)', () => {
  function blank() {
    const home = new FakeHomeRepository();
    home.spending = emptyMonth;
    home.budgetList = [];
    home.receiptList = [];
    return home;
  }

  it('is a blank invoice: Nº 0001, a grey $0.00, the sentence, blank rows and no older months', async () => {
    await renderHome(blank());
    await loaded();
    expect(screen.getByText('Invoice Nº 0001')).toBeTruthy();
    expect(flat(screen.getByTestId('invoice-total').props.style).color).toBe(colors.zeroAmount);
    expect(screen.getByText('A blank invoice. It fills itself in as you scan.')).toBeTruthy();
    expect(screen.getByLabelText('No budgets yet')).toBeTruthy();
    expect(screen.queryByText('Everything else')).toBeNull();
    expect(screen.queryByTestId('older-months', { includeHiddenElements: true })).toBeNull();
  });

  it('invites a first budget from the note and a first scan, and rings Scan', async () => {
    const router = await renderHome(blank());
    await loaded();
    expect(screen.getByText('Set your first monthly budget')).toBeTruthy();
    expect(screen.getByText('No receipts yet')).toBeTruthy();
    expect(screen.getByText('Tap Scan below to add your first one.')).toBeTruthy();
    expect(screen.queryByRole('link', { name: 'See all' })).toBeNull();
    await waitFor(() => expect(screen.getByTestId('scan-ring')).toBeTruthy());

    await fireEvent.press(screen.getByTestId('invoice-note'));
    await waitFor(() => expect(router.getPathname()).toBe('/budgets'));
  });

  it('shows receipts from earlier months under a blank invoice', async () => {
    const home = blank();
    home.receiptList = [abouRami];
    await renderHome(home);
    await loaded();
    expect(screen.getByText('Abou Rami')).toBeTruthy();
  });
});

describe('Home loading and failing', () => {
  it('bills "you" for an account with no first name', async () => {
    await renderHome(new FakeHomeRepository(), signedIn(null));
    await loaded();
    expect(screen.getByText('Billed to you')).toBeTruthy();
  });

  it('shows a spinner until the figures arrive', async () => {
    const home = new FakeHomeRepository();
    let release: () => void = () => undefined;
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    const original = home.monthSpending.bind(home);
    home.monthSpending = async (month) => {
      await gate;
      return original(month);
    };
    await renderHome(home);

    expect(screen.getByLabelText('Loading')).toBeTruthy();
    await act(async () => release());
    await loaded();
    expect(screen.queryByLabelText('Loading')).toBeNull();
  });

  it('says why it could not load, and loads on Try again', async () => {
    const home = new FakeHomeRepository();
    home.offline = true;
    await renderHome(home);

    await waitFor(() => expect(screen.getByTestId('home-error')).toBeTruthy());
    expect(screen.getByText('Fatourati could not reach the server, so this month’s invoice is not shown. Check the connection.')).toBeTruthy();
    expect(screen.queryByTestId('invoice')).toBeNull();

    home.offline = false;
    await fireEvent.press(screen.getByRole('link', { name: 'Try again' }));
    await loaded();
    expect(screen.queryByTestId('home-error')).toBeNull();
  });

  it('reloads on pull-to-refresh, keeping the invoice if the reload fails', async () => {
    const home = new FakeHomeRepository();
    await renderHome(home);
    await loaded();

    home.spending = { ...november, total: '460.00' };
    const refresh = () => screen.getByTestId('home-scroll').props.refreshControl.props.onRefresh();
    await act(async () => refresh());
    await waitFor(() => expect(screen.getByTestId('invoice-total').props.children).toBe('$460.00'));

    home.offline = true;
    await act(async () => refresh());
    await waitFor(() => expect(screen.getByTestId('home-error')).toBeTruthy());
    expect(screen.getByTestId('invoice-total').props.children).toBe('$460.00');
  });
});

describe('the logo and the category inks (D070)', () => {
  it('shows the ف logo with Fatourati in the header', async () => {
    await renderHome(new FakeHomeRepository());
    await loaded();
    const brand = screen.getByTestId('home-brand');
    expect(brand.props.accessibilityLabel).toBe('Fatourati');
    expect(within(brand).getByTestId('logo', { includeHiddenElements: true })).toBeTruthy(); // hidden from VoiceOver: the name is read
    expect(within(brand).getByText('Fatourati')).toBeTruthy();
  });

  it('compares the month with last month up to the same day, beside the total', async () => {
    const home = new FakeHomeRepository();
    const october = listing(20, 'Spinneys Achrafieh', '2026-10-12', '100.00', 'USD', '2026-10-12T10:00:00Z', 'confirmed', 3);
    home.receiptList = [spinneys, zaatar, october];
    await renderHome(home);
    await loaded();
    const comparison = within(screen.getByTestId('invoice-comparison'));
    expect(comparison.getByText('+$347.80')).toBeTruthy(); // 447.80 against 1–30 October's 100.00
    expect(comparison.getByText('vs 1–30 Oct')).toBeTruthy();
  });

  it('shows no comparison in a first month', async () => {
    const home = new FakeHomeRepository();
    home.receiptList = [spinneys, zaatar];
    await renderHome(home);
    await loaded();
    expect(screen.queryByTestId('invoice-comparison')).toBeNull();
  });

  it('shows where the money went, in the categories’ inks, with Other last', async () => {
    await renderHome(new FakeHomeRepository());
    await loaded();
    const split = within(screen.getByTestId('invoice-split'));
    for (const label of ['Groceries 41%', 'Pharmacy 22%', 'Eating out 16%', 'Other 21%']) expect(split.getByText(label)).toBeTruthy();
    expect(flat(screen.getByTestId('split-Groceries').props.style).backgroundColor).toBe(colors.inkGroceries);
    expect(flat(screen.getByTestId('split-Other').props.style).backgroundColor).toBe(colors.inkOther);
  });

  it('marks each budget with its ink, and gives recent receipts the paper letter tile and the category in its ink', async () => {
    await renderHome(new FakeHomeRepository());
    await loaded();
    expect(flat(screen.getByTestId('budget-ink-3').props.style).backgroundColor).toBe(colors.inkGroceries);
    const tileView = screen.getByTestId('recent-31-tile', { includeHiddenElements: true }); // VoiceOver reads the shop name
    expect(within(tileView).getByText('S', { includeHiddenElements: true })).toBeTruthy();
    expect(flat(tileView.props.style).backgroundColor).toBe(colors.paperClean); // D078, look B: a shop with no logo
    expect(flat(within(screen.getByTestId('recent-31')).getByText('Groceries').props.style).color).toBe(colors.inkGroceries);
  });

  it('shows no colour bar on a blank invoice', async () => {
    const home = new FakeHomeRepository();
    home.spending = emptyMonth;
    home.budgetList = [];
    home.receiptList = [];
    await renderHome(home);
    await loaded();
    expect(screen.queryByTestId('invoice-split')).toBeNull();
  });
});

describe('Coming up and the bell (D065)', () => {
  it('shows the next two payments under the invoice, due ones in cobalt, and opens the Subscriptions page', async () => {
    const router = await renderHome(new FakeHomeRepository(), signedIn(), new FakeSubscriptionsRepository());
    await loaded();
    await waitFor(() => expect(screen.getByTestId('coming-up')).toBeTruthy());
    const coming = within(screen.getByTestId('coming-up'));
    expect(coming.getByText('Generator (ishtirak)')).toBeTruthy();
    expect(coming.getByText('Tomorrow · every month')).toBeTruthy();
    expect(coming.getByText('800,000 LBP')).toBeTruthy();
    expect(coming.getByText('≈ $8.94')).toBeTruthy();
    expect(coming.getByText('In 2 days · every month')).toBeTruthy();
    expect(flat(coming.getByText('In 2 days · every month').props.style).color).toBe(colors.cobalt);
    expect(coming.queryByText('Anghami Plus')).toBeNull(); // two only
    await fireEvent.press(screen.getByTestId('coming-up-see-all'));
    await waitFor(() => expect(router.getPathname()).toBe('/subscriptions'));
  });

  it('opens a subscription’s own page from its row, as a receipt row opens its receipt (D072)', async () => {
    const router = await renderHome(new FakeHomeRepository(), signedIn(), new FakeSubscriptionsRepository());
    await loaded();
    await waitFor(() => expect(screen.getByTestId('coming-up')).toBeTruthy());
    const first = within(screen.getByTestId('coming-up')).getAllByRole('button')[0];
    await fireEvent.press(first as never);
    await waitFor(() => expect(router.getPathname()).toMatch(/^\/subscription\/\d+$/));
  });

  it('invites a first subscription when there are none, and opens the form (D066)', async () => {
    const router = await renderHome(new FakeHomeRepository());
    await loaded();
    await waitFor(() => expect(screen.getByTestId('coming-up-invite')).toBeTruthy());
    expect(screen.queryByTestId('coming-up')).toBeNull();
    expect(screen.queryByTestId('coming-up-see-all')).toBeNull();
    expect(screen.getByText('Pay for something every month?')).toBeTruthy();
    await fireEvent.press(screen.getByRole('link', { name: 'Add a subscription' }));
    await waitFor(() => expect(router.getPathname()).toBe('/subscription-form'));
  });

  it('shows no invite once a subscription exists', async () => {
    await renderHome(new FakeHomeRepository(), signedIn(), new FakeSubscriptionsRepository());
    await loaded();
    await waitFor(() => expect(screen.getByTestId('coming-up')).toBeTruthy());
    expect(screen.queryByTestId('coming-up-invite')).toBeNull();
  });

  it('puts a dot on the bell while something is unread, and the bell opens Notifications', async () => {
    const notes = new FakeNotificationsRepository();
    notes.items = [notification(1, 'subscription_due', 'Your Netflix is due in 2 days', '$9.99 on Wednesday, 2 December.')];
    const router = await renderHome(new FakeHomeRepository(), signedIn(), noSubscriptions(), notes);
    await loaded();
    await waitFor(() => expect(screen.getByTestId('home-notifications-dot')).toBeTruthy());
    expect(screen.getByRole('button', { name: 'Notifications, 1 new' })).toBeTruthy();
    await fireEvent.press(screen.getByTestId('home-notifications'));
    await waitFor(() => expect(router.getPathname()).toBe('/notifications'));
  });
});

describe('the forecast (D088, design canvas Z1)', () => {
  it('writes the sum out on its own sheet between the invoice and Coming up', async () => {
    const home = new FakeHomeRepository();
    home.forecastResult = november22;
    await renderHome(home, signedIn(), new FakeSubscriptionsRepository());
    await loaded();
    await waitFor(() => expect(screen.getByTestId('forecast')).toBeTruthy());
    const forecast = within(screen.getByTestId('forecast'));
    expect(forecast.getByRole('header', { name: 'Forecast' })).toBeTruthy();
    expect(forecast.getByText('By 30 Nov')).toBeTruthy();
    expect(forecast.getByLabelText('Spent so far, 1–22 Nov, $447.80')).toBeTruthy();
    expect(forecast.getByLabelText('8 more days, at your usual $15.40 a day, $123.20')).toBeTruthy();
    expect(forecast.getByLabelText('Netflix, due 25 Nov, $9.99')).toBeTruthy();
    expect(forecast.getByText('November should end at')).toBeTruthy();
    expect(forecast.getByTestId('forecast-end').props.children).toBe('≈ $581');
    expect(forecast.getByText('Usual day: what you spent a day in Aug–Oct')).toBeTruthy();
    expect(forecast.queryByText('How?')).toBeNull(); // the sum is the explanation
    // In order down the page: invoice, forecast, Coming up, recent receipts, each its own sheet.
    await waitFor(() => expect(screen.getByTestId('coming-up')).toBeTruthy());
    const order = screen.getAllByTestId(/^(invoice|forecast|coming-up|recent)$/).map((node) => node.props.testID);
    expect([...new Set(order)]).toEqual(['invoice', 'forecast', 'coming-up', 'recent']);
  });

  it('says when the first forecast comes in a first month with receipts', async () => {
    await renderHome(new FakeHomeRepository());
    await loaded();
    await waitFor(() => expect(screen.getByTestId('forecast')).toBeTruthy());
    const forecast = within(screen.getByTestId('forecast'));
    expect(forecast.getByText('Your first forecast comes on 1 December')).toBeTruthy();
    expect(forecast.getByText('It needs a month of your receipts to learn what you usually spend a day.')).toBeTruthy();
  });

  it('shows nothing on a blank invoice, or when the forecast cannot be loaded', async () => {
    const home = new FakeHomeRepository();
    home.spending = emptyMonth;
    home.receiptList = [];
    await renderHome(home);
    await loaded();
    expect(screen.queryByTestId('forecast')).toBeNull();

    const failing = new FakeHomeRepository();
    failing.forecast = () => Promise.reject(new Error('down'));
    await renderHome(failing);
    await loaded();
    expect(screen.queryByTestId('forecast')).toBeNull();
    expect(screen.getByTestId('recent')).toBeTruthy(); // the rest of Home is there
  });
});

describe('Coming up and Recent receipts on their own sheets (D088, design canvas C2)', () => {
  it('titles each sheet, with See all on the right, and keeps the rows as they were', async () => {
    await renderHome(new FakeHomeRepository(), signedIn(), new FakeSubscriptionsRepository());
    await loaded();
    await waitFor(() => expect(screen.getByTestId('coming-up')).toBeTruthy());
    expect(within(screen.getByTestId('coming-up')).getByRole('header', { name: 'Coming up' })).toBeTruthy();
    expect(within(screen.getByTestId('coming-up')).getByText('Generator (ishtirak)')).toBeTruthy();
    const recent = within(screen.getByTestId('recent'));
    expect(recent.getByRole('header', { name: 'Recent receipts' })).toBeTruthy();
    expect(recent.getByText('Spinneys Achrafieh')).toBeTruthy();
    expect(recent.getByTestId('recent-see-all')).toBeTruthy();
  });
});
