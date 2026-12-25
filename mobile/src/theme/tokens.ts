/** Finova design tokens, mirrored from static/css/app.css (light and dark :root values). */
export type Palette = {
  bg: string;
  surface: string;
  surface2: string;
  text: string;
  muted: string;
  border: string;
  borderStrong: string;
  accent: string;
  accentStrong: string;
  buttonText: string;
  warning: string;
  danger: string;
  dangerText: string;
};

export const light: Palette = {
  bg: '#f4f6f8',
  surface: '#ffffff',
  surface2: '#eef1f4',
  text: '#17202a',
  muted: '#566270',
  border: '#d9dee5',
  borderStrong: '#8b96a3',
  accent: '#126b55',
  accentStrong: '#0b503f',
  buttonText: '#ffffff',
  warning: '#8a5700',
  danger: '#a82c2c',
  dangerText: '#ffffff',
};

export const dark: Palette = {
  bg: '#0d131a',
  surface: '#151e28',
  surface2: '#1d2834',
  text: '#edf2f6',
  muted: '#a8b3bf',
  border: '#32404e',
  borderStrong: '#64758a',
  accent: '#67d6b5',
  accentStrong: '#8ce5ca',
  buttonText: '#10251f',
  warning: '#ffc76b',
  danger: '#ff8f8f',
  dangerText: '#2b0a0a',
};

export const radius = { control: 9, panel: 14 };
export const space = { xs: 4, sm: 8, md: 12, lg: 16, xl: 24, xxl: 32 };
/** Minimum touch target (2.75rem in the web app). */
export const tap = 44;
