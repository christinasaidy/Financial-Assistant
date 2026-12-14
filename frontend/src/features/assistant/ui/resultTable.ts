import { formatLbp, formatUsd } from '@/shared/format/money';

/**
 * The fallback table (shown when no written answer passed the backend's number check), laid out for reading (her
 * choice of 2026-12-14, "merge money"): a query's currency, amount and amount_usd columns become one amount cell
 * ("12,400,094 LBP" over "≈ $138.55", as Home shows pounds); dates read as the answers write them; column names in
 * words; a TOTAL row in USD when the rows add up. The saved columns and rows stay exact; only this view changes, so
 * chats saved before it are drawn the same way.
 */

export type TableCell = { text: string; sub: string | null };
export type ResultTable = {
  headers: string[];
  /** Right-aligned columns: amounts and other numbers. */
  numeric: boolean[];
  rows: TableCell[][];
  /** "$237.36", or null when the rows do not add up (prices, averages) or there is nothing to add. */
  total: string | null;
};

type Raw = { columns: string[]; rows: (string | null)[][] };

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October',
  'November', 'December'];
const DATE = /^(\d{4})-(\d{2})-(\d{2})(T(\d{2}):(\d{2}):(\d{2})[^ ]*)?$/;
const NUMBER = /^-?\d+(\.\d+)?$/;
// Amounts in the row's currency even without a *_usd twin. Named exactly, so a count such as "total_receipts" is
// never shown as money.
const MONEY = /^(total|total_spent|line_total|amount|amount_spent|spent|price|unit_price|price_paid|cost)$/i;
// Figures that never add up across rows (the backend's _NOT_ADDED rule): prices, averages, one figure repeated.
const NOT_ADDED = /price|cheapest|average|_in_all$/i;
const LABELS: Record<string, string> = {
  total_spent: 'Total', total: 'Total', line_total: 'Amount', receipt_date: 'Date', item_name: 'Item', vendor: 'Shop',
  category: 'Category', brand: 'Brand', quantity: 'Qty', times: 'Times',
};

function label(column: string): string {
  const name = column.toLowerCase().replace(/_usd$/, '');
  const known = LABELS[name];
  if (known) return known;
  const words = name.replace(/_/g, ' ').trim();
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/** Every value of a date column in the same shape: whole years, whole months, or days. */
function dateKind(values: (string | null)[]): 'year' | 'month' | 'day' | null {
  const parts = values.filter((value): value is string => value !== null).map((value) => DATE.exec(value));
  if (parts.length === 0 || parts.some((part) => part === null)) return null;
  const midnight = parts.every((part) => !part![4] || (part![5] === '00' && part![6] === '00' && part![7] === '00'));
  const timed = parts.some((part) => part![4]);
  if (timed && midnight && parts.every((part) => part![2] === '01' && part![3] === '01')) return 'year';
  if (timed && midnight && parts.every((part) => part![3] === '01')) return 'month';
  return 'day';
}

function dateText(value: string, kind: 'year' | 'month' | 'day'): string {
  const [, year, month, day] = DATE.exec(value)!;
  const monthWord = MONTHS[Number(month) - 1];
  if (kind === 'year') return year!;
  if (kind === 'month') return `${monthWord} ${year}`;
  return `${Number(day)} ${monthWord} ${year}`;
}

function plainNumber(value: string): string {
  if (!value.includes('.')) return value;
  const [whole, fraction = ''] = value.split('.');
  if (/^0*$/.test(fraction)) return whole!;
  return fraction.length > 2 ? formatUsd(value).replace('$', '') : value;
}

/** Sum of decimal strings, exact to a millionth (enough for cents after rounding). */
function sum(values: string[]): string {
  let micros = 0n;
  for (const value of values) {
    const negative = value.startsWith('-');
    const [whole, fraction = ''] = value.replace('-', '').split('.');
    const part = BigInt(whole! + fraction.padEnd(6, '0').slice(0, 6));
    micros += negative ? -part : part;
  }
  const negative = micros < 0n;
  const digits = (negative ? -micros : micros).toString().padStart(7, '0');
  return `${negative ? '-' : ''}${digits.slice(0, -6)}.${digits.slice(-6)}`;
}

export function resultTable(raw: Raw): ResultTable {
  const names = raw.columns.map((column) => column.toLowerCase());
  const currencyAt = names.indexOf('currency');
  const usdTwin = (at: number) => names.indexOf(`${names[at]}_usd`);
  const isMoney = (at: number) =>
    !names[at]!.endsWith('_usd') && currencyAt >= 0 && at !== currencyAt && (usdTwin(at) >= 0 || MONEY.test(names[at]!));
  const moneyAt = names.map((_, at) => at).filter(isMoney);
  const usedTwins = new Set(moneyAt.map(usdTwin).filter((at) => at >= 0));
  const hidden = new Set<number>([...usedTwins, ...(moneyAt.length > 0 ? [currencyAt] : [])]);
  const shown = names.map((_, at) => at).filter((at) => !hidden.has(at));
  const kinds = shown.map((at) => (moneyAt.includes(at) ? null : dateKind(raw.rows.map((row) => row[at] ?? null))));

  const cell = (row: (string | null)[], at: number, kind: ReturnType<typeof dateKind>): TableCell => {
    const value = row[at] ?? null;
    if (value === null) return { text: '—', sub: null };
    if (moneyAt.includes(at) && NUMBER.test(value)) {
      const currency = row[currencyAt];
      const twin = usdTwin(at) >= 0 ? (row[usdTwin(at)] ?? null) : null;
      if (currency === 'LBP') return { text: formatLbp(value), sub: twin && NUMBER.test(twin) ? `≈ ${formatUsd(twin)}` : null };
      if (currency === 'USD') return { text: formatUsd(value), sub: null };
      return { text: plainNumber(value), sub: null };
    }
    if (names[at]!.endsWith('_usd') && NUMBER.test(value)) return { text: formatUsd(value), sub: null };
    if (kind) return { text: dateText(value, kind), sub: null };
    if (NUMBER.test(value)) return { text: plainNumber(value), sub: null };
    return { text: value, sub: null };
  };

  const rows = raw.rows.map((row) => shown.map((at, index) => cell(row, at, kinds[index] ?? null)));
  const numeric = shown.map((at) => moneyAt.includes(at) || raw.rows.every((row) => row[at] == null || NUMBER.test(row[at]!)));

  // One figure to add: the USD twin of the one amount column, or the one *_usd column shown on its own.
  const usdSources = [...moneyAt.map(usdTwin).filter((at) => at >= 0), ...shown.filter((at) => names[at]!.endsWith('_usd'))];
  const addable = usdSources.length === 1 && !NOT_ADDED.test(names[usdSources[0]!]!) && raw.rows.length > 1;
  const usdValues = addable ? raw.rows.map((row) => row[usdSources[0]!]) : [];
  const total = addable && usdValues.every((value) => value != null && NUMBER.test(value))
    ? formatUsd(sum(usdValues as string[]))
    : null;

  return { headers: shown.map((at) => label(raw.columns[at]!)), numeric, rows, total };
}
