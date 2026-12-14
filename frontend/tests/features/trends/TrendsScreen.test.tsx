/** The Trends page (D097) inside expo-router's test router, with a fake data source. */

import { act, fireEvent, renderRouter, screen, waitFor, within } from 'expo-router/testing-library';
import { router as appRouter } from 'expo-router';
import { Text } from 'react-native';

import { TrendsError } from '@/features/trends/domain';
import { TrendsScreen } from '@/features/trends/ui/TrendsScreen';
import { colors } from '@/shared/theme';

import { FakeTrendsRepository, eightRises, fullTrends, month, rise, sixMonths, trendsService } from './fakes';

jest.setTimeout(30_000);

function flat(style: unknown) {
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  return require('react-native').StyleSheet.flatten(style) as Record<string, unknown>;
}

async function renderTrends(repository = new FakeTrendsRepository()) {
  const router = await renderRouter(
    { index: () => <Text>Home</Text>, trends: () => <TrendsScreen service={trendsService(repository).service} /> },
    { initialUrl: '/trends' },
  );
  return { router, repository };
}

async function loaded() {
  await waitFor(() => expect(screen.queryByLabelText('Loading')).toBeNull());
}

describe('the three panels', () => {
  it('opens each panel with its sentence', async () => {
    await renderTrends();
    await loaded();
    expect(screen.getByText('July to December 2026, in USD')).toBeTruthy();
    expect(screen.getByText('December so far: $308.65. Your monthly average is $387.80.')).toBeTruthy();
    expect(screen.getByText('8 items cost more than the first time you bought them in this period.')).toBeTruthy();
    expect(screen.getByText('This month 26% was paid in lira.')).toBeTruthy();
  });

  it('draws six bars, the current month in cobalt and the others in ink, with a dashed average line', async () => {
    await renderTrends();
    await loaded();
    for (let index = 0; index < 5; index += 1) expect(flat(screen.getByTestId(`trends-bar-${index}`).props.style).backgroundColor).toBe(colors.ink);
    expect(flat(screen.getByTestId('trends-bar-5').props.style).backgroundColor).toBe(colors.cobalt);
    // The tallest month (March, 528.36) is the full height; December is 308.65 / 528.36 of it.
    expect(flat(screen.getByTestId('trends-bar-2').props.style).height).toBe(120);
    expect(flat(screen.getByTestId('trends-bar-5').props.style).height).toBeCloseTo((308.65 / 528.36) * 120, 5);
    expect(screen.getByTestId('trends-average-line')).toBeTruthy();
    expect(screen.getByText('Dashed line: your average')).toBeTruthy();
    expect(screen.getByLabelText('December, $308.65')).toBeTruthy();
  });

  it('draws no average line when no complete month has spending, and the sentence says only so far', async () => {
    const repository = new FakeTrendsRepository();
    repository.trends = { months: [...sixMonths.slice(0, 5).map((m, i) => month(i, '0.00', null)), month(5, '40.00', '0.0000')], averageUsd: null, priceRises: [] };
    await renderTrends(repository);
    await loaded();
    expect(screen.getByText('December so far: $40.00.')).toBeTruthy();
    expect(screen.queryByTestId('trends-average-line')).toBeNull();
  });
});

describe('the price table', () => {
  it('shows the first 6 rows, biggest first, and expands the rest under See all 8', async () => {
    await renderTrends();
    await loaded();
    expect(screen.getByTestId('trends-rise-0')).toBeTruthy();
    expect(within(screen.getByTestId('trends-rise-0')).getByText('Ice cream')).toBeTruthy();
    expect(within(screen.getByTestId('trends-rise-0')).getByText('+275%')).toBeTruthy();
    expect(within(screen.getByTestId('trends-rise-0')).getByText('$1.20')).toBeTruthy();
    expect(within(screen.getByTestId('trends-rise-0')).getByText('$4.50')).toBeTruthy();
    expect(screen.getByTestId('trends-rise-5')).toBeTruthy();
    expect(screen.queryByTestId('trends-rise-6')).toBeNull();
    await fireEvent.press(screen.getByText('See all 8'));
    expect(screen.getByTestId('trends-rise-6')).toBeTruthy();
    expect(screen.getByTestId('trends-rise-7')).toBeTruthy();
    expect(screen.queryByTestId('trends-see-all')).toBeNull();
  });

  it('has no See all with 6 rows or fewer', async () => {
    const repository = new FakeTrendsRepository();
    repository.trends = { ...fullTrends, priceRises: eightRises.slice(0, 6) };
    await renderTrends(repository);
    await loaded();
    expect(screen.getByTestId('trends-rise-5')).toBeTruthy();
    expect(screen.queryByTestId('trends-see-all')).toBeNull();
  });

  it('says so, with no table, when nothing got dearer', async () => {
    const repository = new FakeTrendsRepository();
    repository.trends = { ...fullTrends, priceRises: [] };
    await renderTrends(repository);
    await loaded();
    expect(screen.getByText('No item got more expensive at the same shop in this period.')).toBeTruthy();
    expect(screen.queryByTestId('trends-table')).toBeNull();
  });

  it('writes one rise in the singular', async () => {
    const repository = new FakeTrendsRepository();
    repository.trends = { ...fullTrends, priceRises: [rise('Tea', 'Happy', '2.00', '3.00', 50)] };
    await renderTrends(repository);
    await loaded();
    expect(screen.getByText('1 item cost more than the first time you bought it in this period.')).toBeTruthy();
  });
});

describe('paid in lira vs dollars', () => {
  it('splits each month in ink for dollars and the muted grey for lira', async () => {
    await renderTrends();
    await loaded();
    expect(flat(screen.getByTestId('trends-split-usd-5').props.style).flex).toBe(74);
    expect(flat(screen.getByTestId('trends-split-usd-5').props.style).backgroundColor).toBe(colors.ink);
    expect(flat(screen.getByTestId('trends-split-lbp-5').props.style).flex).toBe(26);
    expect(flat(screen.getByTestId('trends-split-lbp-5').props.style).backgroundColor).toBe(colors.inkOther);
    expect(screen.getByText('70% LBP')).toBeTruthy(); // August
  });

  it('shows an empty bar and "–" for a month with no spending', async () => {
    const repository = new FakeTrendsRepository();
    repository.trends = { ...fullTrends, months: [month(0, '0.00', null), ...sixMonths.slice(1)] };
    await renderTrends(repository);
    await loaded();
    expect(within(screen.getByTestId('trends-split-0')).getByText('–')).toBeTruthy();
    expect(screen.queryByTestId('trends-split-usd-0')).toBeNull();
    expect(screen.queryByTestId('trends-split-lbp-0')).toBeNull();
  });
});

describe('the empty page, loading and errors', () => {
  it('shows one sentence and no panels without receipts', async () => {
    const repository = new FakeTrendsRepository();
    repository.trends = { months: sixMonths.map((_, i) => month(i, '0.00', null)), averageUsd: null, priceRises: [] };
    await renderTrends(repository);
    await loaded();
    expect(screen.getByText('Trends appear once you have receipts.')).toBeTruthy();
    expect(screen.queryByTestId('trends-spent')).toBeNull();
    expect(screen.queryByTestId('trends-prices')).toBeNull();
    expect(screen.queryByTestId('trends-lira')).toBeNull();
  });

  it('shows a spinner and no panel while loading', async () => {
    const repository = new FakeTrendsRepository();
    repository.load = () => new Promise(() => undefined);
    await renderTrends(repository);
    expect(screen.getByLabelText('Loading')).toBeTruthy();
    expect(screen.queryByTestId('trends-spent')).toBeNull();
  });

  it('says so and tries again when the server fails', async () => {
    const repository = new FakeTrendsRepository();
    repository.failure = new TrendsError('network', 'offline');
    await renderTrends(repository);
    await waitFor(() => expect(screen.getByText('The server could not send your trends.')).toBeTruthy());
    repository.failure = null;
    await fireEvent.press(screen.getByText('Try again'));
    await waitFor(() => expect(screen.getByTestId('trends-spent')).toBeTruthy());
    expect(repository.loads).toBe(2);
  });

  it('goes back to Home with the back button', async () => {
    const router = await renderRouter(
      { index: () => <Text>Home</Text>, trends: () => <TrendsScreen service={trendsService().service} /> },
      { initialUrl: '/' },
    );
    await act(() => appRouter.push('/trends'));
    await loaded();
    await fireEvent.press(screen.getByTestId('trends-back'));
    await waitFor(() => expect(router.getPathname()).toBe('/'));
  });
});
