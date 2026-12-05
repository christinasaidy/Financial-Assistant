/**
 * Making a category where one is picked (D068): the "+ New" chip at the end of a row of chips (the budget form, a
 * receipt's Change category and Split items sheets), and "+ New category" at the end of the Category page the
 * category row opens (D081: the subscription form, Review and the add-by-hand form). The sheet it opens makes a
 * category, which is then chosen. Fake backends, inside expo-router's test router.
 */
import { fireEvent, renderRouter, screen, waitFor, within } from 'expo-router/testing-library';
import { StyleSheet } from 'react-native';

import { BudgetsService } from '@/features/budgets/application/budgetsService';
import { BudgetFormScreen } from '@/features/budgets/ui/BudgetFormScreen';
import { CategoriesService } from '@/features/categories/application/categoriesService';
import { ReceiptsService } from '@/features/receipts/application/receiptsService';
import { ChangeCategoryScreen, SplitItemsScreen } from '@/features/receipts/ui/ReceiptSheets';
import { ScanService } from '@/features/scan/application/scanService';
import { ReviewScreen } from '@/features/scan/ui/ReviewScreen';
import { ManualReceiptScreen } from '@/features/scan/ui/ManualReceiptScreen';
import { SubscriptionFormScreen } from '@/features/subscriptions/ui/SubscriptionFormScreen';
import { colors } from '@/shared/theme';

import { FakeBudgetsRepository } from '../budgets/fakes';
import { FakeReceiptsRepository } from '../receipts/fakes';
import { FakeScanRepository } from '../scan/fakes';
import { FakeSubscriptionsRepository, MONDAY, subscriptionsService } from '../subscriptions/fakes';
import { FakeCategoriesRepository } from './fakes';

jest.setTimeout(30_000);

function flat(style: unknown) {
  return StyleSheet.flatten(style as never) as Record<string, unknown>;
}

const checked = (name: string) => screen.getByRole('radio', { name }).props.accessibilityState.checked;

const sheet = () => within(screen.getByTestId('new-category-sheet'));

async function makeCategory(name: string) {
  await fireEvent.changeText(sheet().getByLabelText('Name'), name);
  await fireEvent.press(sheet().getByRole('button', { name: 'Create category' }));
}

// Each opens one screen with its own fake backend and a fake for creating categories.
const screens = {
  async budgetForm(categories: CategoriesService) {
    await renderRouter(
      { index: () => <BudgetFormScreen service={new BudgetsService(new FakeBudgetsRepository())} categoriesService={categories} /> },
      { initialUrl: '/?month=2026-11' },
    );
    await waitFor(() => expect(screen.getByTestId('category-6')).toBeTruthy()); // Bills has no budget in the fake
  },
  async subscriptionForm(categories: CategoriesService) {
    const { service } = subscriptionsService(new FakeSubscriptionsRepository());
    await renderRouter({ index: () => <SubscriptionFormScreen service={service} categoriesService={categories} today={() => MONDAY} /> }, { initialUrl: '/' });
    await waitFor(() => expect(screen.getByTestId('subscription-save')).toBeTruthy());
    await fireEvent.press(screen.getByTestId('category-row'));
  },
  async changeCategory(categories: CategoriesService) {
    const service = new ReceiptsService(new FakeReceiptsRepository());
    await renderRouter({ index: () => <ChangeCategoryScreen service={service} categoriesService={categories} /> }, { initialUrl: '/?id=31' });
    await waitFor(() => expect(screen.getByRole('radio', { name: 'Groceries' })).toBeTruthy());
  },
  async review(categories: CategoriesService) {
    const service = new ScanService(new FakeScanRepository());
    await renderRouter(
      { index: () => <ReviewScreen service={service} categoriesService={categories} today={() => new Date(2026, 10, 26, 10)} /> },
      { initialUrl: '/?id=100' },
    );
    await waitFor(() => expect(screen.getByTestId('review-sheet')).toBeTruthy());
    await fireEvent.press(screen.getByTestId('category-row'));
  },
  async manualForm(categories: CategoriesService) {
    const service = new ScanService(new FakeScanRepository());
    await renderRouter(
      { index: () => <ManualReceiptScreen service={service} categoriesService={categories} today={() => new Date(2026, 10, 26, 10)} /> },
      { initialUrl: '/' },
    );
    await waitFor(() => expect(screen.getByLabelText('Shop')).toBeTruthy());
    await fireEvent.press(screen.getByTestId('category-row'));
  },
};

/** Where each screen's way to make a category is: a chip in a row of chips, or the link on the Category page. */
const onPage = new Set(['subscriptionForm', 'review', 'manualForm']);

describe.each(Object.entries(screens))('making a category on %s', (name, open) => {
  let repository: FakeCategoriesRepository;
  let categories: CategoriesService;
  const page = onPage.has(name);
  const newOne = () => (page ? screen.getByRole('link', { name: '+ New category' }) : screen.getByRole('button', { name: '+ New' }));

  beforeEach(async () => {
    repository = new FakeCategoriesRepository();
    categories = new CategoriesService(repository);
    await open(categories);
  });

  it('is an outlined chip at the end of the row, or a link under the Category page’s list', async () => {
    if (page) {
      expect(within(screen.getByTestId('category-page')).getByRole('link', { name: '+ New category' })).toBeTruthy();
      return;
    }
    const group = screen.getAllByLabelText('Category').find((node) => node.props.accessibilityRole === 'radiogroup');
    const chips = within(group as NonNullable<typeof group>).getAllByRole(/radio|button/);
    expect(chips.at(-1)?.props.accessibilityLabel).toBe('+ New');
    expect(flat(chips.at(-1)?.props.style)).toMatchObject({ backgroundColor: 'transparent', borderColor: colors.chipBorder });
  });

  it('on the Category page, shows the form in place of the list, not in a second sheet over it (D086)', async () => {
    if (!page) return;
    await fireEvent.press(newOne());
    // Two sheets closing at once left the screen dimmed on the iPhone: the form is part of the page itself.
    expect(within(screen.getByTestId('category-page')).getByTestId('new-category-sheet')).toBeTruthy();
    expect(screen.queryByRole('radiogroup', { name: 'Category' })).toBeNull();
    await fireEvent.press(sheet().getByRole('link', { name: 'Cancel' }));
    expect(screen.getByRole('radio', { name: 'Groceries' })).toBeTruthy(); // back to the list, still on the page
    expect(screen.getByTestId('category-page')).toBeTruthy();
  });

  it('opens the NEW CATEGORY sheet and makes the category, which is chosen', async () => {
    await fireEvent.press(newOne());
    expect(screen.getByText('New category')).toBeTruthy();
    expect(sheet().getByRole('link', { name: 'Cancel' })).toBeTruthy();
    await makeCategory('  Pets ');
    await waitFor(() => expect(screen.queryByText('New category')).toBeNull()); // the sheet closed
    expect(repository.created).toEqual(['Pets']);
    if (page) {
      // The page closes too, and the row shows it.
      await waitFor(() => expect(screen.queryByTestId('category-page')).toBeNull());
      expect(screen.getByTestId('category-row').props.accessibilityLabel).toBe('Category, Pets');
    } else expect(checked('Pets')).toBe(true);
  });

  it('shows the backend’s sentence under the field and keeps the sheet open', async () => {
    repository.rejectWith = 'There is already a category called Groceries';
    await fireEvent.press(newOne());
    await makeCategory('groceries');
    await waitFor(() => expect(screen.getByText('There is already a category called Groceries')).toBeTruthy());
    expect(sheet().getByText('New category')).toBeTruthy();
    expect(screen.queryByRole('radio', { name: 'groceries' })).toBeNull();
    // typing again clears it
    await fireEvent.changeText(sheet().getByLabelText('Name'), 'Groceries 2');
    expect(screen.queryByText('There is already a category called Groceries')).toBeNull();
  });

  it('says when it cannot reach Fatourati', async () => {
    repository.offline = true;
    await fireEvent.press(newOne());
    await makeCategory('Pets');
    await waitFor(() => expect(screen.getByText("Can't reach Fatourati. Check your connection and try again.")).toBeTruthy());
  });

  it('asks for a name before sending anything', async () => {
    await fireEvent.press(newOne());
    await makeCategory('   ');
    await waitFor(() => expect(screen.getByText('Enter a name for the category.')).toBeTruthy());
    expect(repository.created).toEqual([]);
  });

  it('creates nothing on Cancel, and opens empty next time', async () => {
    await fireEvent.press(newOne());
    await fireEvent.changeText(sheet().getByLabelText('Name'), 'Pets');
    await fireEvent.press(sheet().getByRole('link', { name: 'Cancel' }));
    await waitFor(() => expect(screen.queryByText('New category')).toBeNull());
    expect(repository.created).toEqual([]);
    expect(screen.queryByRole('radio', { name: 'Pets' })).toBeNull();
    await fireEvent.press(newOne());
    expect(sheet().getByLabelText('Name').props.value).toBe('');
  });
});

describe('the + New chip on Split items', () => {
  it('is at the end of every item’s row, and makes the category for that item only', async () => {
    const categories = new CategoriesService(new FakeCategoriesRepository());
    const service = new ReceiptsService(new FakeReceiptsRepository());
    await renderRouter({ index: () => <SplitItemsScreen service={service} categoriesService={categories} /> }, { initialUrl: '/?id=31' });
    await waitFor(() => expect(screen.getByTestId('split-0')).toBeTruthy());
    expect(screen.getAllByRole('button', { name: '+ New' })).toHaveLength(5); // Spinneys has five items
    await fireEvent.press(within(screen.getByTestId('split-3')).getByRole('button', { name: '+ New' }));
    await makeCategory('Olive shop');
    await waitFor(() => expect(screen.queryByText('New category')).toBeNull());
    const selected = (index: number) => screen.getByTestId(`split-${index}-100`).props.accessibilityState.checked;
    expect(selected(3)).toBe(true);
    expect(selected(0)).toBe(false); // the new category is in every item's row, chosen only for the fourth
  });
});
