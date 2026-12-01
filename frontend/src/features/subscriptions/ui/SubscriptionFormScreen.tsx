import { useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useState, type ReactNode } from 'react';
import { ActivityIndicator, Alert, KeyboardAvoidingView, Platform, ScrollView, StyleSheet, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { colors } from '@/shared/theme';
import { AppText, Button, Chip, PaperSheet, SegmentedChoice, TextField, TextLink } from '@/shared/ui';

import type { CategoriesService } from '@/features/categories/application/categoriesService';
import { NewCategoryChip } from '@/features/categories/ui/NewCategoryChip';

import type { SubscriptionsService } from '../application/subscriptionsService';
import {
  checkAmount,
  checkNextPayment,
  SubscriptionsError,
  typedDate,
  type Category,
  type Currency,
  type RemindDays,
  type Repeats,
  type Subscription,
} from '../domain';
import { errorSentence, problemSentence } from './subscriptionsText';
import { useSubscriptionsService } from './useSubscriptions';

const currencies = [
  { value: 'USD', label: 'USD' },
  { value: 'LBP', label: 'LBP' },
] as const;

const repeatChoices: { value: Repeats; label: string }[] = [
  { value: 'weekly', label: 'Every week' },
  { value: 'monthly', label: 'Every month' },
  { value: 'yearly', label: 'Every year' },
];

const remindChoices: { value: RemindDays; label: string }[] = [
  { value: 0, label: 'On the day' },
  { value: 1, label: '1 day before' },
  { value: 2, label: '2 days before' },
  { value: null, label: 'Don’t remind me' },
];

/** "9.99" stays; "800000.00" -> "800000" for pounds. */
function editableAmount(item: Subscription): string {
  return item.currency === 'LBP' ? String(Math.round(Number.parseFloat(item.amount))) : String(Number.parseFloat(item.amount));
}

type Errors = { name: string | null; amount: string | null; date: string | null; form: string | null };
const noErrors: Errors = { name: null, amount: null, date: null, form: null };

type Props = { service?: SubscriptionsService; categoriesService?: CategoriesService; today?: () => Date };

/**
 * Add or edit a subscription (D065), a sheet like the budget form on clean paper: NEW SUBSCRIPTION / Cancel, "Add
 * something you pay for regularly.", NAME, AMOUNT with USD / LBP, REPEATS, NEXT PAYMENT, CATEGORY (Subscriptions
 * first, and chosen for a new one), REMIND ME (2 days before unless changed), Save subscription. Editing adds an
 * outlined Remove subscription, which asks first.
 */
export function SubscriptionFormScreen({ service, categoriesService, today = () => new Date() }: Props) {
  const subscriptions = useSubscriptionsService(service);
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const params = useLocalSearchParams<{ id?: string }>();
  const editingId = params.id ? Number(params.id) : null;

  const [categories, setCategories] = useState<Category[] | null>(null);
  const [editing, setEditing] = useState<Subscription | null>(null);
  const [loadError, setLoadError] = useState<SubscriptionsError | null>(null);
  const [name, setName] = useState('');
  const [amount, setAmount] = useState('');
  const [currency, setCurrency] = useState<Currency>('USD');
  const [repeats, setRepeats] = useState<Repeats>('monthly');
  const [nextPayment, setNextPayment] = useState('');
  const [categoryId, setCategoryId] = useState<number | null>(null);
  const [remindDays, setRemindDays] = useState<RemindDays>(2);
  const [errors, setErrors] = useState<Errors>(noErrors);
  const [busy, setBusy] = useState<'save' | 'remove' | null>(null);

  useEffect(() => {
    let active = true;
    subscriptions
      .formData()
      .then(({ categories: loaded, list }) => {
        if (!active) return;
        // The Subscriptions category first: it is where a subscription belongs unless the user says otherwise.
        setCategories([...loaded.filter((item) => item.id === list.categoryId), ...loaded.filter((item) => item.id !== list.categoryId)]);
        const existing = editingId !== null ? list.subscriptions.find((item) => item.id === editingId) : undefined;
        if (existing) {
          setEditing(existing);
          setName(existing.name);
          setAmount(editableAmount(existing));
          setCurrency(existing.currency);
          setRepeats(existing.repeats);
          setNextPayment(typedDate(existing.nextPayment));
          setCategoryId(existing.categoryId);
          setRemindDays(existing.remindDays);
        } else {
          setCategoryId(list.categoryId);
        }
      })
      .catch((error: unknown) => {
        if (active) setLoadError(error instanceof SubscriptionsError ? error : new SubscriptionsError('unexpected', String(error)));
      });
    return () => {
      active = false;
    };
    // Loaded once, for the subscription the form was opened with.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const clear = (field: keyof Errors) => setErrors((current) => ({ ...current, [field]: null, form: null }));

  async function save() {
    if (busy) return;
    const checkedAmount = checkAmount(amount, currency);
    const checkedDate = checkNextPayment(nextPayment, today());
    const found: Errors = {
      name: name.trim() ? null : problemSentence('name-missing', currency),
      amount: 'problem' in checkedAmount ? problemSentence(checkedAmount.problem, currency) : null,
      date: 'problem' in checkedDate ? problemSentence(checkedDate.problem, currency) : null,
      form: null,
    };
    setErrors(found);
    if (found.name || 'problem' in checkedAmount || 'problem' in checkedDate) return;
    setBusy('save');
    try {
      await subscriptions.save(
        { name: name.trim(), amount: checkedAmount.amount, currency, repeats, nextPayment: checkedDate.nextPayment, categoryId, remindDays },
        editingId,
      );
      router.back();
    } catch (error) {
      setErrors({ ...noErrors, form: errorSentence(error as SubscriptionsError, 'save') });
      setBusy(null);
    }
  }

  function remove() {
    if (!editing || busy) return;
    Alert.alert(`Remove ${editing.name}?`, 'Payments already added stay on your invoices.', [
      { text: 'Cancel', style: 'cancel' },
      {
        text: 'Remove',
        style: 'destructive',
        onPress: async () => {
          setBusy('remove');
          try {
            await subscriptions.remove(editing.id);
            router.back();
          } catch (error) {
            setErrors({ ...noErrors, form: errorSentence(error as SubscriptionsError, 'remove') });
            setBusy(null);
          }
        },
      },
    ]);
  }

  return (
    <KeyboardAvoidingView style={styles.fill} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
      <PaperSheet color="paperClean" crease={0.15} creaseTileWidth={520} tear={null} shadow={null} outerStyle={styles.fill} style={styles.fill}>
        <ScrollView contentContainerStyle={[styles.content, { paddingBottom: 22 + insets.bottom }]} keyboardShouldPersistTaps="handled" testID="subscription-form">
          <View style={styles.between}>
            <AppText cap color="cobalt">
              {editingId !== null ? 'Edit subscription' : 'New subscription'}
            </AppText>
            <TextLink label="Cancel" onPress={() => router.back()} />
          </View>
          <AppText weight={600} size={25} tracking={-0.02} accessibilityRole="header" style={styles.heading}>
            {editing ? editing.name : 'Add something you pay for regularly.'}
          </AppText>

          {!categories && !loadError ? <ActivityIndicator color={colors.inkMuted} accessibilityLabel="Loading" /> : null}
          {loadError ? (
            <View style={styles.loadError}>
              <AppText size={14} color="redText">
                {errorSentence(loadError, 'load')}
              </AppText>
              <TextLink label="Close" onPress={() => router.back()} />
            </View>
          ) : null}

          {categories ? (
            <View style={styles.fields}>
              <TextField
                label="Name"
                value={name}
                onChangeText={(value) => {
                  setName(value);
                  clear('name');
                }}
                error={errors.name}
                placeholder="Netflix"
                autoCapitalize="words"
                maxLength={80}
                returnKeyType="next"
              />
              <TextField
                label="Amount"
                value={amount}
                onChangeText={(value) => {
                  setAmount(value);
                  clear('amount');
                }}
                error={errors.amount}
                placeholder={currency === 'USD' ? '9.99' : '800,000'}
                keyboardType="decimal-pad"
              />
              <SegmentedChoice
                label="Currency"
                choices={currencies}
                value={currency}
                onChange={(value) => {
                  setCurrency(value);
                  clear('amount');
                }}
                testIDPrefix="currency"
              />
              <ChipGroup label="Repeats" choices={repeatChoices} value={repeats} onChange={setRepeats} testIDPrefix="repeats" />
              <TextField
                label="Next payment"
                value={nextPayment}
                onChangeText={(value) => {
                  setNextPayment(value);
                  clear('date');
                }}
                error={errors.date}
                placeholder="02/12/2026"
                keyboardType="numbers-and-punctuation"
              />
              <ChipGroup
                label="Category"
                choices={categories.map((item) => ({ value: item.id as number | null, label: item.name }))}
                value={categoryId}
                onChange={setCategoryId}
                testIDPrefix="category"
                extra={
                  <NewCategoryChip
                    service={categoriesService}
                    onCreated={(category) => {
                      setCategories([...categories, category]);
                      setCategoryId(category.id);
                    }}
                  />
                }
              />
              <ChipGroup label="Remind me" choices={remindChoices} value={remindDays} onChange={setRemindDays} testIDPrefix="remind" />

              {errors.form ? (
                <AppText size={14} color="redText" accessibilityLiveRegion="polite">
                  {errors.form}
                </AppText>
              ) : null}

              <View style={styles.buttons}>
                <Button label="Save subscription" onPress={() => void save()} busy={busy === 'save'} disabled={busy === 'remove'} testID="subscription-save" />
                {editing ? <Button kind="secondary" label="Remove subscription" onPress={remove} busy={busy === 'remove'} disabled={busy === 'save'} /> : null}
              </View>
            </View>
          ) : null}
        </ScrollView>
      </PaperSheet>
    </KeyboardAvoidingView>
  );
}

function ChipGroup<T>({
  label,
  choices,
  value,
  onChange,
  testIDPrefix,
  extra,
}: {
  label: string;
  choices: { value: T; label: string }[];
  value: T;
  onChange: (value: T) => void;
  testIDPrefix: string;
  /** Sits at the end of the row, after the choices (the Category row's "+ New"). */
  extra?: ReactNode;
}) {
  return (
    <View>
      <AppText cap color="fieldLabel" importantForAccessibility="no" accessibilityElementsHidden>
        {label}
      </AppText>
      <View accessibilityRole="radiogroup" accessibilityLabel={label} style={styles.chips}>
        {choices.map((choice) => (
          <Chip
            key={String(choice.value)}
            label={choice.label}
            selected={choice.value === value}
            onPress={() => onChange(choice.value)}
            testID={`${testIDPrefix}-${String(choice.value)}`}
          />
        ))}
        {extra}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  content: { paddingTop: 30, paddingHorizontal: 22 },
  between: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  heading: { marginTop: 10, marginBottom: 18, lineHeight: 27.5 },
  loadError: { gap: 8 },
  fields: { gap: 22 },
  chips: { marginTop: 10, flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  buttons: { gap: 10, marginTop: 4 },
});
