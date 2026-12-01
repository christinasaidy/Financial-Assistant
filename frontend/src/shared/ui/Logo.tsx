import Svg, { Path, Rect } from 'react-native-svg';

import { colors } from '../theme';

/**
 * The letter ف from Noto Naskh Arabic Bold, as an outline in a 100 × 100 box at the size of font-size 64, centred
 * on its ink (the dot and the tail included): a typeset letter is centred on the font's box and sits off-centre.
 */
export const FA_PATH =
  'M41.84 73.71Q34.10 73.71 30.16 70.19Q26.22 66.67 26.22 60.08Q26.22 58.74 26.54 56.98Q26.86 55.22 27.50 53.04L30.32 53.04Q30.26 53.87 30.19 54.70Q30.13 55.54 30.13 56.24Q30.13 59.95 31.60 62.00Q33.07 64.05 36.08 65.07Q37.62 65.58 39.63 65.87Q41.65 66.16 44.14 66.16Q48.30 66.16 52.18 65.90Q56.05 65.65 59.44 65.17Q62.83 64.69 65.62 63.95Q68.40 63.22 70.45 62.32Q70.26 61.36 69.97 60.34Q69.68 59.31 69.30 58.16Q67.50 59.50 65.17 60.37Q62.83 61.23 60.53 61.23Q57.20 61.23 55.15 59.22Q53.10 57.20 53.10 53.74Q53.10 50.35 54.38 47.22Q55.66 44.08 57.65 42.22Q59.76 40.30 61.94 40.30Q64.94 40.30 67.76 43.12Q70.58 45.94 72.18 50.86Q73.01 53.36 73.39 56.14Q73.78 58.93 73.78 62.00Q73.78 62.77 73.68 63.95Q73.58 65.14 73.14 66.38Q72.69 67.63 71.54 68.53Q68.78 70.26 65.36 71.28Q61.94 72.30 58.03 72.85Q54.13 73.39 50.03 73.55Q45.94 73.71 41.84 73.71ZM61.74 55.79Q63.02 55.79 64.56 55.50Q66.10 55.22 67.82 54.64Q66.22 51.25 64.37 49.58Q62.51 47.92 60.59 47.92Q58.99 47.92 57.71 49.10Q56.43 50.29 56.43 52.14Q56.43 53.68 58.00 54.74Q59.57 55.79 61.74 55.79ZM61.87 36.02Q58.61 33.33 56.94 31.41Q58.42 29.94 59.60 28.69Q60.78 27.44 61.74 26.29Q62.45 27.06 63.60 28.21Q64.75 29.36 66.35 30.90Q65.58 31.98 64.46 33.26Q63.34 34.54 61.87 36.02Z';

type Props = {
  /** Width and height in points: 30 in Home's header (D070). */
  size?: number;
  /** What VoiceOver reads; leave it out where the name is written beside the logo. */
  accessibilityLabel?: string;
};

/** Fatourati's logo (D070): the white letter ف on a cobalt tile with rounded corners (24 of 100). */
export function Logo({ size = 30, accessibilityLabel }: Props) {
  return (
    <Svg
      width={size}
      height={size}
      viewBox="0 0 100 100"
      accessible={accessibilityLabel !== undefined}
      accessibilityLabel={accessibilityLabel}
      accessibilityElementsHidden={accessibilityLabel === undefined}
      importantForAccessibility={accessibilityLabel === undefined ? 'no-hide-descendants' : 'yes'}
      testID="logo"
    >
      <Rect width={100} height={100} rx={24} fill={colors.cobalt} />
      <Path d={FA_PATH} fill={colors.white} />
    </Svg>
  );
}
