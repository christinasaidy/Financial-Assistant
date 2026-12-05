import { useState } from 'react';
import { Modal, Pressable, ScrollView, StyleSheet, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { categoryInk, colors, touchTarget, type ColorName } from '@/shared/theme';
import { AppText, LineIcon, PaperSheet, TextLink } from '@/shared/ui';

import type { CategoriesService } from '../application/categoriesService';
import type { Category } from '../domain';
import { NewCategoryForm } from './NewCategoryChip';

type Props = {
  categories: readonly Category[];
  /** The category chosen, or the guess until the user chooses; null asks "Choose a category". */
  value: number | null;
  onChange: (id: number) => void;
  /** Called with a category made from the page's "+ New category"; the screen adds it to its list. It is also chosen. */
  onCreated: (category: Category) => void;
  /** The guess, marked "Suggested" on the page. */
  suggestedId?: number | null;
  /** "Suggested from the store" beside the label, while the value is still the guess. */
  suggestedNote?: boolean;
  /** What is being filed, under the page's heading: "Zaatar w Zeit · $9.50". */
  context?: string;
  error?: string;
  /** The label's colour: the forms' field label, or ink on Review. */
  labelColor?: ColorName;
  service?: CategoriesService;
};

/**
 * The category as one row (D081), in place of a row of chips: the cap CATEGORY, then the chosen category's ink square
 * and name with ›, underlined like a field. A tap opens the Category page, listing every category with its ink, the
 * chosen one ticked and the guess marked "Suggested"; a tap there chooses and comes back, and "+ New category" makes
 * one and chooses it. With nothing chosen the row asks "Choose a category" in cobalt; with an error its line and
 * message are red. Used by the add-by-hand form, Review and the subscription form.
 */
export function CategoryField({
  categories,
  value,
  onChange,
  onCreated,
  suggestedId = null,
  suggestedNote = false,
  context,
  error,
  labelColor = 'fieldLabel',
  service,
}: Props) {
  const insets = useSafeAreaInsets();
  const [open, setOpen] = useState(false);
  // The page shows the list, or the NEW CATEGORY form in its place (D086): never a second sheet over this one.
  const [making, setMaking] = useState(false);
  const chosen = categories.find((category) => category.id === value) ?? null;

  const choose = (id: number) => {
    onChange(id);
    setOpen(false);
  };

  return (
    <View>
      <View style={styles.between}>
        <AppText cap color={labelColor} importantForAccessibility="no" accessibilityElementsHidden>
          Category
        </AppText>
        {suggestedNote && chosen ? (
          <AppText size={12.5} color="inkMuted">
            Suggested from the store
          </AppText>
        ) : null}
      </View>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={chosen ? `Category, ${chosen.name}` : 'Choose a category'}
        accessibilityHint={error ?? 'Opens the list of categories'}
        onPress={() => {
          setMaking(false);
          setOpen(true);
        }}
        style={({ pressed }) => [styles.row, error ? styles.rowError : null, pressed ? styles.pressed : null]}
        testID="category-row"
      >
        {chosen ? (
          <>
            <View style={[styles.square, { backgroundColor: colors[categoryInk(chosen.name)] }]} />
            <AppText size={16} style={styles.grow} numberOfLines={1}>
              {chosen.name}
            </AppText>
            <LineIcon name="chevronRight" size={16} color="inkMuted" />
          </>
        ) : (
          <>
            <AppText size={16} weight={500} color="cobalt" style={styles.grow}>
              Choose a category
            </AppText>
            <LineIcon name="chevronRight" size={16} color="cobalt" />
          </>
        )}
      </Pressable>
      {error ? (
        <AppText size={13} color="redText" accessibilityLiveRegion="polite" style={styles.error}>
          {error}
        </AppText>
      ) : null}

      <Modal visible={open} animationType="slide" presentationStyle="fullScreen" onRequestClose={() => setOpen(false)}>
        <PaperSheet color="paperClean" crease={0.15} creaseTileWidth={520} tear={null} shadow={null} outerStyle={styles.fill} style={styles.fill}>
          <ScrollView
            contentContainerStyle={[styles.page, { paddingTop: 12 + insets.top, paddingBottom: 22 + insets.bottom }]}
            keyboardShouldPersistTaps="handled"
            testID="category-page"
          >
            {making ? (
              <View style={styles.making}>
                <NewCategoryForm
                  service={service}
                  onCancel={() => setMaking(false)}
                  onCreated={(category) => {
                    onCreated(category);
                    choose(category.id);
                  }}
                />
              </View>
            ) : (
              <>
                <View style={styles.top}>
                  <Pressable accessibilityRole="button" accessibilityLabel="Back" onPress={() => setOpen(false)} style={styles.back} testID="category-page-back">
                    <LineIcon name="chevronLeft" />
                  </Pressable>
                  <AppText cap color="cobalt">
                    Category
                  </AppText>
                </View>
                <AppText weight={600} size={25} tracking={-0.02} accessibilityRole="header" style={styles.heading}>
                  What was it for?
                </AppText>
                {context ? (
                  <AppText size={14} color="inkMuted" style={styles.context}>
                    {context}
                  </AppText>
                ) : null}
                <View accessibilityRole="radiogroup" accessibilityLabel="Category" style={styles.list}>
                  {categories.map((category) => {
                    const picked = category.id === value;
                    return (
                      <Pressable
                        key={category.id}
                        accessibilityRole="radio"
                        accessibilityLabel={category.name}
                        accessibilityState={{ checked: picked }}
                        onPress={() => choose(category.id)}
                        style={({ pressed }) => [styles.choice, pressed ? styles.pressed : null]}
                        testID={`category-${category.id}`}
                      >
                        <View style={[styles.square, { backgroundColor: colors[categoryInk(category.name)] }]} />
                        <View style={styles.name}>
                          <AppText size={16} numberOfLines={1} style={styles.shrink}>
                            {category.name}
                          </AppText>
                          {category.id === suggestedId ? (
                            <AppText size={12.5} color="inkMuted">
                              Suggested
                            </AppText>
                          ) : null}
                        </View>
                        {picked ? <LineIcon name="check" size={18} color="cobalt" /> : null}
                      </Pressable>
                    );
                  })}
                </View>
                <View style={styles.newLink}>
                  <TextLink label="+ New category" size={15} onPress={() => setMaking(true)} testID="new-category" />
                </View>
              </>
            )}
          </ScrollView>
        </PaperSheet>
      </Modal>
    </View>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  between: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  row: { flexDirection: 'row', alignItems: 'center', gap: 10, minHeight: 46, paddingLeft: 2, borderBottomWidth: 1, borderBottomColor: colors.fieldLine },
  rowError: { borderBottomWidth: 2, borderBottomColor: colors.redText },
  pressed: { backgroundColor: colors.segmentTrack },
  square: { width: 10, height: 10 },
  grow: { flex: 1 },
  error: { marginTop: 6 },
  page: { paddingHorizontal: 22 },
  // The NEW CATEGORY form sits 30 px under the top, as in the "+ New" chip's sheet.
  making: { paddingTop: 18 },
  top: { flexDirection: 'row', alignItems: 'center', gap: 4, marginLeft: -14 },
  back: { width: touchTarget, height: touchTarget, alignItems: 'center', justifyContent: 'center' },
  heading: { marginTop: 8, lineHeight: 27.5 },
  context: { marginTop: 6 },
  list: { marginTop: 16, borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: colors.ruleSoft },
  choice: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    minHeight: 54,
    borderTopWidth: StyleSheet.hairlineWidth,
    borderTopColor: colors.ruleSoft,
  },
  name: { flex: 1, flexDirection: 'row', alignItems: 'baseline', gap: 8, minWidth: 0 },
  shrink: { flexShrink: 1 },
  newLink: { minHeight: 52, justifyContent: 'center' },
});
