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
 * the budget form's clean paper (D046).
 */
export function NewCategoryChip({ onCreated, compact = false, testID = 'new-category', service }: Props) {
  const insets = useSafeAreaInsets();
  const [open, setOpen] = useState(false);

  return (
    <>
      <Chip label="+ New" role="button" compact={compact} onPress={() => setOpen(true)} testID={testID} />
      <Modal visible={open} animationType="slide" presentationStyle="pageSheet" onRequestClose={() => setOpen(false)}>
        <KeyboardAvoidingView style={styles.fill} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
          <PaperSheet color="paperClean" crease={0.15} creaseTileWidth={520} tear={null} shadow={null} outerStyle={styles.fill} style={styles.fill}>
            <ScrollView contentContainerStyle={[styles.content, { paddingBottom: 22 + insets.bottom }]} keyboardShouldPersistTaps="handled">
              {open ? (
                <NewCategoryForm
                  service={service}
                  onCancel={() => setOpen(false)}
                  onCreated={(category) => {
                    setOpen(false);
                    onCreated(category);
                  }}
                />
              ) : null}
            </ScrollView>
          </PaperSheet>
        </KeyboardAvoidingView>
      </Modal>
    </>
  );
}

type FormProps = {
  onCreated: (category: Category) => void;
  onCancel: () => void;
  service?: CategoriesService;
};

/**
 * The NEW CATEGORY form: the cap and Cancel, a Name field, Create category. The backend's own sentence shows under
 * the field when it refuses the name. It starts empty each time it is shown. Shown in the "+ New" chip's sheet, and
 * in place of the list on the Category page (D081), which is already a full-screen page: a second sheet on top of
 * it could not close together with it, and left the screen dimmed (D086).
 */
export function NewCategoryForm({ onCreated, onCancel, service }: FormProps) {
  const [name, setName] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const create = async () => {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      const category = await categoriesServiceOf(service).create(name);
      setBusy(false);
      onCreated(category);
    } catch (caught) {
      setError(sentence(caught));
      setBusy(false);
    }
  };

  return (
    <View testID="new-category-sheet">
      <View style={styles.between}>
        <AppText cap color="cobalt">
          New category
        </AppText>
        <TextLink label="Cancel" onPress={onCancel} testID="new-category-cancel" />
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
    </View>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  content: { paddingTop: 30, paddingHorizontal: 22 },
  between: { flexDirection: 'row', justifyContent: 'space-between' },
  fields: { marginTop: 22, gap: 22 },
});
