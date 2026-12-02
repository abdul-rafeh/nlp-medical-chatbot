import { Platform } from 'react-native';

export const Colors = {
  primary: '#17665B',
  primaryDark: '#124E46',
  primaryLight: '#EAF3EE',
  primaryMuted: '#D6E9E0',

  accent: '#17665B',
  accentLight: '#EAF3EE',

  background: '#F7F8F4',
  surface: '#FFFFFF',
  surfaceElevated: '#FFFFFF',
  surfacePressed: '#F1F5F9',

  text: '#192F35',
  textSecondary: '#61736F',
  textTertiary: '#71817B',

  border: '#DEE5DF',
  borderLight: '#F1F5F9',

  error: '#EF4444',
  errorLight: '#FEF2F2',
  errorDark: '#DC2626',

  success: '#10B981',
  successLight: '#ECFDF5',

  warning: '#F59E0B',
  warningLight: '#FFFBEB',

  sourceFDA: '#059669',
  sourceNIH: '#0D9488',
  sourcePubMed: '#0891B2',
  sourceDefault: '#17665B',

  userBubble: '#17665B',
  userBubbleText: '#FFFFFF',
  assistantBubble: '#FFFFFF',
  assistantBubbleText: '#1E293B',

  inputBackground: '#F7F8F4',
  inputFocused: '#FFFFFF',
  placeholder: '#71817B',
  disabled: '#CBD5E1',

  overlay: 'rgba(15, 23, 42, 0.5)',

  gradientStart: '#17665B',
  gradientEnd: '#17665B',
};

export const Spacing = {
  xs: 4,
  sm: 8,
  md: 12,
  lg: 16,
  xl: 20,
  xxl: 24,
  xxxl: 32,
};

export const Radius = {
  sm: 8,
  md: 12,
  lg: 16,
  xl: 20,
  xxl: 24,
  full: 9999,
};

export const Shadows = Platform.select({
  ios: {
    sm: {
      shadowColor: '#192F35',
      shadowOffset: { width: 0, height: 1 },
      shadowOpacity: 0.04,
      shadowRadius: 3,
    },
    md: {
      shadowColor: '#192F35',
      shadowOffset: { width: 0, height: 2 },
      shadowOpacity: 0.08,
      shadowRadius: 8,
    },
    lg: {
      shadowColor: '#192F35',
      shadowOffset: { width: 0, height: 4 },
      shadowOpacity: 0.12,
      shadowRadius: 16,
    },
  },
  default: {
    sm: { elevation: 1 },
    md: { elevation: 3 },
    lg: { elevation: 8 },
  },
})!;

export const Fonts = Platform.select({
  ios: {
    sans: 'system-ui',
    serif: 'ui-serif',
    rounded: 'ui-rounded',
    mono: 'ui-monospace',
  },
  default: {
    sans: 'normal',
    serif: 'serif',
    rounded: 'normal',
    mono: 'monospace',
  },
  web: {
    sans: "system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif",
    serif: "Georgia, 'Times New Roman', serif",
    rounded: "'SF Pro Rounded', 'Hiragino Maru Gothic ProN', Meiryo, 'MS PGothic', sans-serif",
    mono: "SFMono-Regular, Menlo, Monaco, Consolas, 'Liberation Mono', 'Courier New', monospace",
  },
});
