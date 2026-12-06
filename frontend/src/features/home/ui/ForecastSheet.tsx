import { StyleSheet, View } from 'react-native';

import { colors } from '@/shared/theme';
import { AppText, DoubleRule, SectionSheet } from '@/shared/ui';

import type { Forecast } from '../domain/types';
import {
  FIRST_FORECAST_REASON,
  daysRow,
  dueRows,
  endAmount,
  endLabel,
  firstForecastLine,
  forecastBy,
  spentRow,
  usualDayNote,
  type ForecastRow,
} from './forecastText';

type Props =
  /** The month's forecast. */
  | { forecast: Forecast; today?: undefined }
  /** The user's first month: no usual day yet, so the day the first forecast comes. */
  | { forecast: null; today: Date };

/**
 * The forecast on Home (D088, design canvas Z1), under the invoice on its own sheet: the sum written out in the
 * invoice's ruled rows (spent so far, the days left at the usual day, each subscription still due), a double rule,
 * "November should end at ≈ $581", and where the usual day comes from. The sum is the explanation, so there is no
 * "How?". In a first month, the day the first forecast comes.
 */
export function ForecastSheet(props: Props) {
  if (props.forecast === null) {
    return (
      <SectionSheet title="Forecast" first testID="forecast">
        <AppText weight={600} size={16}>
          {firstForecastLine(props.today)}
        </AppText>
        <AppText size={14} color="inkSoft" style={styles.reason}>
          {FIRST_FORECAST_REASON}
        </AppText>
      </SectionSheet>
    );
  }
  const { forecast } = props;
  const rows = [spentRow(forecast), daysRow(forecast), ...dueRows(forecast)].filter((row): row is ForecastRow => row !== null);
  return (
    <SectionSheet title="Forecast" right={<AppText cap>{forecastBy(forecast)}</AppText>} first testID="forecast">
      {rows.map((row) => (
        <View key={row.label} style={styles.row} accessible accessibilityLabel={`${row.label}, ${row.sub}, ${row.amount}`}>
          <View style={styles.label}>
            <AppText size={14}>{row.label}</AppText>
            <AppText font="mono" size={11.5} color="inkSoft" style={styles.sub}>
              {row.sub}
            </AppText>
          </View>
          <AppText font="mono" size={15}>
            {row.amount}
          </AppText>
        </View>
      ))}
      <DoubleRule style={styles.double} />
      <View style={styles.end} accessible accessibilityLabel={`${endLabel(forecast)} about ${endAmount(forecast).replace('≈ ', '')}`}>
        <AppText weight={600} size={16} style={styles.label}>
          {endLabel(forecast)}
        </AppText>
        <AppText font="mono" weight={500} size={30} tracking={-0.04} testID="forecast-end">
          {endAmount(forecast)}
        </AppText>
      </View>
      <AppText font="mono" size={11} color="inkSoft" style={styles.note}>
        {usualDayNote(forecast)}
      </AppText>
    </SectionSheet>
  );
}

const styles = StyleSheet.create({
  row: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'baseline',
    gap: 12,
    paddingVertical: 9,
    borderTopWidth: 1,
    borderTopColor: colors.ruleSoft,
  },
  label: { flex: 1, minWidth: 0 },
  sub: { marginTop: 2 },
  double: { marginTop: 2 },
  end: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'baseline', gap: 12, paddingTop: 12 },
  note: { marginTop: 10, textAlign: 'right' },
  reason: { marginTop: 6, lineHeight: 20 },
});
