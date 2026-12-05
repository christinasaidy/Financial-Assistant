import { useState } from 'react';
import { KeyboardAvoidingView, Modal, Platform, ScrollView, StyleSheet, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { AppText, Button, Chip, PaperSheet, TextField, TextLink } from '@/shared/ui';

import type { CategoriesService } from '../application/categoriesService';
import { CategoriesError, type Category } from '../domain';
import { categoriesServiceOf } from './useCategoriesService';

type Props = {
  /** Called with the new category once it exists; the screen adds it to its row and selects it. */
  onCreated: (category: Category) => void;
  /** The smaller chip of Split items' rows. */
  compact?: boolean;
  /** A chip at the end of a row of chips, or the "+ New category" link at the end of the Category page (D081). */
  look?: 'chip' | 'link';
  /** Each screen sets its own, so chips on one screen do not share ids. */
  testID?: string;
  service?: CategoriesService;
};

function sentence(error: unknown): string {
  if (error instanceof CategoriesError) {
    if (error.code === 'network') return "Can't reach Fatourati. Check your connection and try again.";
    if (error.code === 'rejected') return error.message;
  }
  return 'Fatourati could not create this category. Try again in a moment.';
}

/**
 * The "+ New" chip at the end of a category row (D068): an outlined chip that opens the NEW CATEGORY sheet, on
 * the budget form's clean paper (D046): the cap and Cancel, a Name field, Create category. The backend's own
 * sentence shows under the field when it refuses the name.
 */
export function NewCategoryChip({ onCreated, compact = false, look = 'chip', testID = 'new-category', service }: Props) {
  const insets = useSafeAreaInsets();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const show = () => {
    setName('');
    setError(null);
    setOpen(true);
  };

  const create = async () => {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      const category = await categoriesServiceOf(service).create(name);
      setOpen(false);
      setBusy(false);
      onCreated(category);
    } catch (caught) {
      setError(sentence(caught));
      setBusy(false);
    }
  };

  return (
    <>
      {look === 'link' ? (
        <TextLink label="+ New category" size={15} onPress={show} testID={testID} />
      ) : (
        <Chip label="+ New" role="button" compact={compact} onPress={show} testID={testID} />
      )}
      <Modal visible={open} animationType="slide" presentationStyle="pageSheet" onRequestClose={() => setOpen(false)}>
        <KeyboardAvoidingView style={styles.fill} behavior={Platform.OS === 'ios' ? 'padding' : undefined} testID="new-category-sheet">
          <PaperSheet color="paperClean" crease={0.15} creaseTileWidth={520} tear={null} shadow={null} outerStyle={styles.fill} style={styles.fill}>
            <ScrollView contentContainerStyle={[styles.content, { paddingBottom: 22 + insets.bottom }]} keyboardShouldPersistTaps="handled">
              <View style={styles.between}>
                <AppText cap color="cobalt">
                  New category
                </AppText>
                <TextLink label="Cancel" onPress={() => setOpen(false)} testID="new-category-cancel" />
              </View>
              <View style={styles.fields}>
                <TextField
                  label="Name"
                  value={name}
                  onChangeText={(value) => {
                    setName(value);
                    setError(null);
                  }}
                  error={error}
                  autoFocus
                  autoCapitalize="sentences"
                  returnKeyType="done"
                  onSubmitEditing={() => void create()}
                />
                <Button label="Create category" onPress={() => void create()} busy={busy} />
              </View>
            </ScrollView>
          </PaperSheet>
        </KeyboardAvoidingView>
      </Modal>
    </>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  content: { paddingTop: 30, paddingHorizontal: 22 },
  between: { flexDirection: 'row', justifyContent: 'space-between' },
  fields: { marginTop: 22, gap: 22 },
});
