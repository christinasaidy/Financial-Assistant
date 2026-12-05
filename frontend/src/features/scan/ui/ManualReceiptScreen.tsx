import * as Crypto from 'expo-crypto';
import { useRouter } from 'expo-router';
import { useEffect, useMemo, useState, type ComponentProps } from 'react';
import { ActivityIndicator, KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, TextInput, View, type ViewStyle } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import type { CategoriesService } from '@/features/categories/application/categoriesService';
import { CategoryField } from '@/features/categories/ui/CategoryField';
import { colors, fonts, touchTarget } from '@/shared/theme';
import { AppText, Button, Chip, LineIcon, PaperSheet, SegmentedChoice, TextField, TextLink } from '@/shared/ui';

import type { ScanService } from '../application/scanService';
import {
  checkManual,
  emptyManualDraft,
  guessCategory,
  itemsAddUp,
  itemsTotal,
  REPEATING_CATEGORY,
  REPEATS_CHOICES,
  type Category,
  type ManualDraft,
  type ManualItem,
  type ManualProblems,
  type ReceiptSummary,
} from '../domain';
import { useScanService } from './ReadingScreen';
import { money, scanErrorSentence } from './scanText';

const currencies = [
  { value: 'USD', label: 'USD' },
  { value: 'LBP', label: 'LBP' },
] as const;

type Props = { service?: ScanService; categoriesService?: CategoriesService; today?: () => Date };

/**
 * Add a receipt by hand (D069), a sheet like the subscription form on clean paper: ADD WITHOUT A RECEIPT / Cancel,
 * SHOP, DATE (today), AMOUNT with USD / LBP, REPEATS, CATEGORY as one row that opens the Category page (D081),
 * ITEMS (optional, D080: a name and a price each, not asked for a payment that repeats), Save. The category is
 * guessed from the shop while it is typed (an earlier receipt from it, else Transport for a ride app) until the user
 * picks one. Saving files a confirmed receipt with its items, or one named after the shop, and opens Filed.
 */
export function ManualReceiptScreen({ service, categoriesService, today = () => new Date() }: Props) {
  const scan = useScanService(service);
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const [loaded, setLoaded] = useState<{ categories: Category[]; receipts: ReceiptSummary[] } | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [draft, setDraft] = useState<ManualDraft>(() => emptyManualDraft(today()));
  // What the user chose themselves; until then the guess for the shop applies.
  const [chosen, setChosen] = useState<number | null>(null);
  const [problems, setProblems] = useState<ManualProblems>({});
  const [failure, setFailure] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // One key for this form: a Save sent again after a lost answer returns what the first one saved (D072).
  const [requestKey] = useState(() => Crypto.randomUUID());

  useEffect(() => {
    let active = true;
    scan
      .loadManual()
      .then((result) => active && setLoaded(result))
      .catch((error: unknown) => active && setLoadError(scanErrorSentence(error)));
    return () => {
      active = false;
    };
  }, [scan]);

  const guess = useMemo(() => (loaded ? guessCategory(draft.shopName, loaded.receipts, loaded.categories) : null), [loaded, draft.shopName]);
  // Something that repeats goes in Subscriptions when the shop gives no better guess (D072).
  const repeatingGuess = draft.repeats !== 'once' ? (loaded?.categories.find((category) => category.name === REPEATING_CATEGORY)?.id ?? null) : null;
  const categoryId = chosen ?? guess?.categoryId ?? repeatingGuess;

  const change = (patch: Partial<ManualDraft>, field?: keyof ManualProblems) => {
    setDraft((current) => ({ ...current, ...patch }));
    if (field) setProblems((current) => ({ ...current, [field]: undefined }));
    setFailure(null);
  };

  const choose = (id: number) => {
    setChosen(id);
    setProblems((current) => ({ ...current, category: undefined }));
  };

  // A row typed in loses its problem; a row removed moves the ones after it up, so all the item problems go.
  const setItems = (items: ManualItem[], removed = false) => {
    setDraft((current) => ({ ...current, items }));
    if (removed) setProblems((current) => ({ ...current, items: undefined }));
    setFailure(null);
  };
  const editItem = (index: number, patch: Partial<ManualItem>) => {
    setItems(draft.items.map((item, at) => (at === index ? { ...item, ...patch } : item)));
    setProblems((current) => {
      if (!current.items?.[index]) return current;
      const items = { ...current.items };
      delete items[index];
      return { ...current, items };
    });
  };

  async function save() {
    if (busy) return;
    const ready = { ...draft, categoryId };
    const found = checkManual(ready, today());
    setProblems(found);
    if (Object.keys(found).length > 0) return;
    setBusy(true);
    try {
      const id = await scan.saveManual(ready, requestKey);
      router.replace({ pathname: '/scan/filed', params: { id: String(id) } });
    } catch (error) {
      setFailure(scanErrorSentence(error));
      setBusy(false);
    }
  }

  return (
    <KeyboardAvoidingView style={styles.fill} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
      <PaperSheet color="paperClean" crease={0.15} creaseTileWidth={520} tear={null} shadow={null} outerStyle={styles.fill} style={styles.fill}>
        <ScrollView
          contentContainerStyle={[styles.content, { paddingTop: 30 + insets.top, paddingBottom: 22 + insets.bottom }]}
          keyboardShouldPersistTaps="handled"
          testID="manual-form"
        >
          <View style={styles.between}>
            <AppText cap color="cobalt">
              Add without a receipt
            </AppText>
            <TextLink label="Cancel" onPress={() => router.back()} />
          </View>
          <AppText weight={600} size={25} tracking={-0.02} accessibilityRole="header" style={styles.heading}>
            Add something you paid for.
          </AppText>

          {!loaded && !loadError ? <ActivityIndicator color={colors.inkMuted} accessibilityLabel="Loading" /> : null}
          {loadError ? (
            <View style={styles.loadError}>
              <AppText size={14} color="redText">
                {loadError}
              </AppText>
              <TextLink label="Close" onPress={() => router.back()} />
            </View>
          ) : null}

          {loaded ? (
            <View style={styles.fields}>
              <TextField
                label="Shop"
                value={draft.shopName}
                onChangeText={(value) => change({ shopName: value }, 'shop')}
                error={problems.shop}
                placeholder="Bolt"
                autoCapitalize="words"
                maxLength={80}
                returnKeyType="next"
              />
              <TextField
                label="Date"
                value={draft.date}
                onChangeText={(value) => change({ date: value }, 'date')}
                error={problems.date}
                placeholder="02/12/2026"
                keyboardType="numbers-and-punctuation"
              />
              <TextField
                label="Amount"
                value={draft.amount}
                onChangeText={(value) => change({ amount: value }, 'amount')}
                error={problems.amount}
                placeholder={draft.currency === 'USD' ? '4.50' : '400,000'}
                keyboardType="decimal-pad"
              />
              <SegmentedChoice
                label="Currency"
                choices={currencies}
                value={draft.currency}
                onChange={(value) => change({ currency: value }, 'amount')}
                testIDPrefix="currency"
              />
              <View>
                <AppText cap color="fieldLabel" importantForAccessibility="no" accessibilityElementsHidden>
                  Repeats
                </AppText>
                <View accessibilityRole="radiogroup" accessibilityLabel="Repeats" style={styles.chips}>
                  {REPEATS_CHOICES.map((choice) => (
                    <Chip
                      key={choice.value}
                      label={choice.label}
                      selected={draft.repeats === choice.value}
                      onPress={() => change({ repeats: choice.value }, 'date')}
                      testID={`repeats-${choice.value}`}
                    />
                  ))}
                </View>
                {draft.repeats !== 'once' ? (
                  <AppText size={12.5} color="inkMuted" style={styles.repeatNote} testID="repeats-note">
                    Saved as paid on this date, and added to Coming up from the next payment.
                  </AppText>
                ) : null}
              </View>
              <CategoryField
                categories={loaded.categories}
                value={categoryId}
                onChange={choose}
                onCreated={(category) => setLoaded({ ...loaded, categories: [...loaded.categories, { id: category.id, name: category.name }] })}
                suggestedId={guess?.categoryId ?? repeatingGuess}
                suggestedNote={chosen === null && guess !== null}
                context={filing(draft)}
                error={problems.category}
                service={categoriesService}
              />
              {draft.repeats === 'once' ? <Items draft={draft} problems={problems.items ?? {}} onEdit={editItem} onItems={setItems} /> : null}

              {failure ? (
                <AppText size={14} color="redText" accessibilityLiveRegion="polite">
                  {failure}
                </AppText>
              ) : null}

              <Button label="Save" onPress={() => void save()} busy={busy} testID="manual-save" />
            </View>
          ) : null}
        </ScrollView>
      </PaperSheet>
    </KeyboardAvoidingView>
  );
}

/** What is being filed, under the Category page's heading: "Zaatar w Zeit · $9.50". */
function filing(draft: ManualDraft): string | undefined {
  const shop = draft.shopName.trim();
  const amount = Number.parseFloat(draft.amount.replace(/,/g, ''));
  const parts = [shop, Number.isFinite(amount) && amount > 0 ? money(amount, draft.currency) : ''].filter(Boolean);
  return parts.length ? parts.join(' · ') : undefined;
}

type ItemsProps = {
  draft: ManualDraft;
  problems: Record<number, string>;
  onEdit: (index: number, patch: Partial<ManualItem>) => void;
  onItems: (items: ManualItem[], removed?: boolean) => void;
};

/**
 * ITEMS (optional) and PRICE (D080, look I1): each item a name and a price, underlined like the form's fields, with
 * × to remove it; "+ Add an item" adds an empty row with the cursor in its name. Under them, as on Review, whether
 * they add up to the amount; it never stops Save. With none, a ride is saved as one item named after the shop.
 */
function Items({ draft, problems, onEdit, onItems }: ItemsProps) {
  const [added, setAdded] = useState<number | null>(null);
  const fits = itemsAddUp(draft);
  const total = itemsTotal(draft);
  const any = draft.items.length > 0;
  return (
    <View testID="manual-items">
      <View style={styles.itemRow}>
        <AppText cap color="fieldLabel" style={styles.grow} importantForAccessibility="no" accessibilityElementsHidden>
          Items (optional)
        </AppText>
        {any ? (
          <AppText cap color="fieldLabel" style={styles.priceLabel} importantForAccessibility="no" accessibilityElementsHidden>
            Price
          </AppText>
        ) : null}
        {any ? <View style={styles.removeSpace} /> : null}
      </View>
      {draft.items.map((item, index) => {
        const number = index + 1;
        const problem = problems[index];
        return (
          <View key={index} testID={`manual-item-${index}`}>
            <View style={styles.itemRow}>
              <ItemInput
                value={item.name}
                onChangeText={(name) => onEdit(index, { name })}
                accessibilityLabel={`Item ${number} name`}
                placeholder="Item"
                autoCapitalize="sentences"
                maxLength={80}
                autoFocus={added === index}
                box={styles.grow}
              />
              <ItemInput
                value={item.price}
                onChangeText={(price) => onEdit(index, { price })}
                accessibilityLabel={`Item ${number} price`}
                placeholder={draft.currency === 'USD' ? '0.00' : '0'}
                keyboardType="decimal-pad"
                numeric
                box={styles.price}
              />
              <Pressable
                accessibilityRole="button"
                accessibilityLabel={`Remove ${item.name.trim() || `item ${number}`}`}
                onPress={() => {
                  setAdded(null);
                  onItems(
                    draft.items.filter((_, at) => at !== index),
                    true,
                  );
                }}
                style={styles.remove}
                testID={`manual-item-remove-${index}`}
              >
                <LineIcon name="close" size={16} color="inkMuted" />
              </Pressable>
            </View>
            {problem ? (
              <AppText size={13} color="redText" accessibilityLiveRegion="polite" style={styles.error}>
                {problem}
              </AppText>
            ) : null}
          </View>
        );
      })}
      <View style={styles.addItem}>
        <TextLink
          label="+ Add an item"
          size={15}
          onPress={() => {
            setAdded(draft.items.length);
            onItems([...draft.items, { name: '', price: '' }]);
          }}
          testID="manual-add-item"
        />
      </View>
      {!any ? (
        <AppText size={12.5} color="inkMuted">
          None for a ride? It is saved as one item named after the shop.
        </AppText>
      ) : null}
      {fits === true ? (
        <View style={styles.fits} testID="manual-items-fit">
          <LineIcon name="check" size={14} color="cobalt" />
          <AppText size={12.5} color="noteText">
            Items add up to the amount
          </AppText>
        </View>
      ) : null}
      {fits === false && total !== null ? (
        <AppText size={12.5} color="redText" style={styles.fitsText} testID="manual-items-mismatch">
          The items add up to {money(total, draft.currency)}, not the amount. Check the amount.
        </AppText>
      ) : null}
    </View>
  );
}

type ItemInputProps = Omit<ComponentProps<typeof TextInput>, 'style'> & { numeric?: boolean; box?: ViewStyle };

/** One of an item's two fields: the form's field without its label, a line under it, 2 px cobalt while typing. */
function ItemInput({ numeric = false, box, ...props }: ItemInputProps) {
  const [focused, setFocused] = useState(false);
  return (
    <View style={[styles.itemField, focused ? styles.itemFocused : null, box]}>
      <TextInput
        {...props}
        placeholderTextColor={colors.placeholder}
        selectionColor={colors.cobalt}
        onFocus={() => setFocused(true)}
        onBlur={() => setFocused(false)}
        style={[styles.itemText, numeric ? styles.numeric : null]}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  content: { paddingHorizontal: 22 },
  between: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  heading: { marginTop: 10, marginBottom: 18, lineHeight: 27.5 },
  loadError: { gap: 8 },
  fields: { gap: 22 },
  chips: { marginTop: 10, flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  error: { marginTop: 6 },
  repeatNote: { marginTop: 8 },
  grow: { flex: 1, minWidth: 0 },
  itemRow: { flexDirection: 'row', alignItems: 'flex-end', gap: 12 },
  priceLabel: { width: 92, textAlign: 'right' },
  price: { width: 92 },
  removeSpace: { width: 32 },
  remove: { width: 32, height: touchTarget, alignItems: 'center', justifyContent: 'center' },
  itemField: { minHeight: 44, justifyContent: 'center', borderBottomWidth: 1, borderBottomColor: colors.fieldLine },
  itemFocused: { borderBottomWidth: 2, borderBottomColor: colors.cobalt },
  itemText: { minHeight: 43, paddingVertical: 0, paddingHorizontal: 2, fontFamily: fonts.sans.regular, fontSize: 16, color: colors.ink },
  numeric: { fontFamily: fonts.mono.regular, textAlign: 'right' },
  addItem: { minHeight: touchTarget, justifyContent: 'center', marginTop: 4 },
  fits: { flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 6 },
  fitsText: { marginTop: 6 },
});
