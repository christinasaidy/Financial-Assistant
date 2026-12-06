import { render, screen } from '@testing-library/react-native';
import { StyleSheet } from 'react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';

import { LaunchScreen } from '@/features/launch/ui/LaunchScreen';
import { colors } from '@/shared/theme';

function flat(style: unknown) {
  return StyleSheet.flatten(style as never) as Record<string, unknown>;
}

async function renderLaunch() {
  await render(
    <SafeAreaProvider initialMetrics={{ frame: { x: 0, y: 0, width: 390, height: 844 }, insets: { top: 59, bottom: 34, left: 0, right: 0 } }}>
      <LaunchScreen />
    </SafeAreaProvider>,
  );
}

describe('LaunchScreen (D089, design canvas L2)', () => {
  it('is the logo on Home’s grey, with no sheet and no فاتورتي', async () => {
    await renderLaunch();
    expect(flat(screen.getByTestId('launch-screen').props.style).backgroundColor).toBe(colors.bg);
    expect(screen.getByTestId('logo', { includeHiddenElements: true }).props.width).toBe(88);
    expect(screen.queryByText('فاتورتي')).toBeNull();
    expect(screen.queryByTestId('crease', { includeHiddenElements: true })).toBeNull();
  });

  it('names the app, says the tagline and keeps the invoice number at the bottom', async () => {
    await renderLaunch();
    expect(flat(screen.getByRole('header', { name: 'Fatourati' }).props.style)).toMatchObject({ fontSize: 28 });
    expect(screen.getByText('Every crumpled receipt, flattened out and accounted for.')).toBeTruthy();
    expect(flat(screen.getByText('Invoice Nº 0001 · USD · LBP').props.style)).toMatchObject({ bottom: 44 });
  });
});
