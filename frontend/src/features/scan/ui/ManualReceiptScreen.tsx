import * as Crypto from 'expo-crypto';
import { useRouter } from 'expo-router';
import { useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, KeyboardAvoidingView, Platform, ScrollView, StyleSheet, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import type { CategoriesService } from '@/features/categories/application/categoriesService';
import { NewCategoryChip } from '@/features/categories/ui/NewCategoryChip';
import { colors } from '@/shared/theme';
import { AppText, Button, Chip, PaperSheet, SegmentedChoice, TextField, TextLink } from '@/shared/ui';

import type { ScanService } from '../application/scanService';
import {
  checkManual,
  emptyManualDraft,
  guessCategory,
  REPEATING_CATEGORY,
  REPEATS_CHOICES,
  type Category,
  type ManualDraft,
  type ManualProblems,
  type ReceiptSummary,
} from '../domain';
import { useScanService } from './ReadingScreen';
import { scanErrorSentence } from './scanText';

const currencies = [
  { value: 'USD', label: 'USD' },
  { value: 'LBP', label: 'LBP' },
] as const;

type Props = { service?: ScanService; categoriesService?: CategoriesService; today?: () => Date };

/**
 * Add a receipt by hand (D069), a sheet like the subscription form on clean paper: ADD WITHOUT A RECEIPT / Cancel,
 * SHOP, DATE (today), AMOUNT with USD / LBP, CATEGORY, WHAT WAS IT? (optional), Save. The category is guessed from
 * the shop while it is typed (an earlier receipt from it, else Transport for a ride app) until the user picks one.
 * Saving files a confirmed receipt with one item and opens Filed, as a scan does.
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
              <View>
                <View style={styles.between}>
                  <AppText cap color="fieldLabel" importantForAccessibility="no" accessibilityElementsHidden>
                    Category
                  </AppText>
                  {chosen === null && guess ? (
                    <AppText size={12.5} color="inkMuted">
                      Suggested from the store
                    </AppText>
                  ) : null}
                </View>
                <View accessibilityRole="radiogroup" accessibilityLabel="Category" style={styles.chips}>
                  {loaded.categories.map((category) => (
                    <Chip key={category.id} label={category.name} selected={category.id === categoryId} onPress={() => choose(category.id)} testID={`category-${category.id}`} />
                  ))}
                  <NewCategoryChip
                    service={categoriesService}
                    onCreated={(category) => {
                      setLoaded({ ...loaded, categories: [...loaded.categories, { id: category.id, name: category.name }] });
                      choose(category.id);
                    }}
                  />
                </View>
                {problems.category ? (
                  <AppText size={13} color="redText" accessibilityLiveRegion="polite" style={styles.error}>
                    {problems.category}
                  </AppText>
                ) : null}
              </View>
              <TextField
                label="What was it? (optional)"
                value={draft.what}
                onChangeText={(value) => change({ what: value })}
                placeholder="Ride"
                autoCapitalize="sentences"
                maxLength={80}
              />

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
});
