/**
 * Appearance preferences: theme, accent, density, corners, font, motion.
 *
 * Stored in localStorage under PREFS_KEY and applied to <html> as data attributes
 * plus a few CSS variables (see styles/global.css). index.html runs a tiny copy of
 * applyPrefs() before first paint so a reload never flashes the wrong theme; keep
 * the two in step if you change keys or attribute names.
 */
import { useSyncExternalStore } from 'react';

export const PREFS_KEY = 'vt:prefs';

export const THEMES = [
  { value: 'black', label: 'Black', swatch: '#000000' },
  { value: 'dark', label: 'Dark', swatch: '#0b0d10' },
  { value: 'light', label: 'Light', swatch: '#fafaf7' },
  { value: 'system', label: 'System', swatch: 'linear-gradient(135deg, #0b0d10 50%, #fafaf7 50%)' },
];

export const ACCENTS = {
  gold: { name: 'Gold', main: '#f5a524', glow: '#ffb224' },
  teal: { name: 'Teal', main: '#14b8a6', glow: '#2dd4bf' },
  cyan: { name: 'Cyan', main: '#22d3ee', glow: '#67e8f9' },
  emerald: { name: 'Emerald', main: '#10b981', glow: '#34d399' },
  sky: { name: 'Sky', main: '#38bdf8', glow: '#7dd3fc' },
  orange: { name: 'Orange', main: '#f97316', glow: '#fb923c' },
  lime: { name: 'Lime', main: '#84cc16', glow: '#a3e635' },
  red: { name: 'Red', main: '#ef4444', glow: '#f87171' },
  slate: { name: 'Slate', main: '#94a3b8', glow: '#cbd5e1' },
};

export const FONTS = {
  inter: { name: 'Inter', stack: '"Inter", ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif' },
  grotesk: { name: 'Grotesk', stack: '"Space Grotesk", "Inter", ui-sans-serif, system-ui, sans-serif' },
  system: { name: 'System', stack: 'ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif' },
  mono: { name: 'Mono', stack: '"JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, monospace' },
};

export const DENSITIES = [
  { value: 'comfortable', label: 'Roomy' },
  { value: 'compact', label: 'Compact' },
];

export const RADII = [
  { value: 'rounded', label: 'Rounded' },
  { value: 'sharp', label: 'Sharp' },
];

export const MOTIONS = [
  { value: 'system', label: 'System' },
  { value: 'reduce', label: 'Reduce' },
  { value: 'full', label: 'Full' },
];

const THEME_COLOR = { light: '#fafaf7', black: '#000000', dark: '#0b0d10' };

export const DEFAULT_PREFS = {
  theme: 'system',
  accent: 'gold',
  density: 'comfortable',
  radius: 'rounded',
  font: 'inter',
  motion: 'system',
};

const oneOf = (value, options, fallback) => (options.includes(value) ? value : fallback);

/** Coerce anything (old or hand-edited storage) into a valid prefs object. */
function sanitize(raw) {
  const p = raw && typeof raw === 'object' ? raw : {};
  return {
    theme: oneOf(p.theme, THEMES.map((t) => t.value), DEFAULT_PREFS.theme),
    accent: oneOf(p.accent, Object.keys(ACCENTS), DEFAULT_PREFS.accent),
    density: oneOf(p.density, DENSITIES.map((d) => d.value), DEFAULT_PREFS.density),
    radius: oneOf(p.radius, RADII.map((r) => r.value), DEFAULT_PREFS.radius),
    font: oneOf(p.font, Object.keys(FONTS), DEFAULT_PREFS.font),
    motion: oneOf(p.motion, MOTIONS.map((m) => m.value), DEFAULT_PREFS.motion),
  };
}

function load() {
  try {
    return sanitize(JSON.parse(localStorage.getItem(PREFS_KEY) || '{}'));
  } catch {
    return { ...DEFAULT_PREFS };
  }
}

const prefersLight = () => window.matchMedia?.('(prefers-color-scheme: light)').matches ?? false;

/** The theme actually shown: "system" resolves to light or dark from the OS. */
export const resolveTheme = (theme) => (theme === 'system' ? (prefersLight() ? 'light' : 'dark') : theme);

export function applyPrefs(prefs) {
  const root = document.documentElement;
  const theme = resolveTheme(prefs.theme);
  const accent = ACCENTS[prefs.accent] ?? ACCENTS.gold;

  root.dataset.theme = theme;
  root.dataset.accent = prefs.accent;
  root.dataset.density = prefs.density;
  root.dataset.radius = prefs.radius;
  root.dataset.font = prefs.font;
  root.classList.toggle('dark', theme !== 'light');
  root.classList.toggle('reduce-motion', prefs.motion === 'reduce');
  root.classList.toggle('motion-full', prefs.motion === 'full');
  root.style.setProperty('--accent', accent.main);
  root.style.setProperty('--accent-glow', accent.glow);
  root.style.setProperty('--font-user', (FONTS[prefs.font] ?? FONTS.inter).stack);

  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', THEME_COLOR[theme]);
}

// ── Tiny external store so every component sees the same prefs ──
let current = load();
const listeners = new Set();
const notify = () => listeners.forEach((fn) => fn());

export function setPrefs(patch) {
  current = sanitize({ ...current, ...patch });
  try {
    localStorage.setItem(PREFS_KEY, JSON.stringify(current));
  } catch {
    /* private mode / storage full: still apply for this session */
  }
  applyPrefs(current);
  notify();
}

export const resetPrefs = () => setPrefs(DEFAULT_PREFS);

const subscribe = (fn) => {
  listeners.add(fn);
  return () => listeners.delete(fn);
};

export const usePrefs = () => useSyncExternalStore(subscribe, () => current);

// Follow OS changes live while theme is "system" (and re-render the toggle icon).
window.matchMedia?.('(prefers-color-scheme: light)').addEventListener?.('change', () => {
  if (current.theme === 'system') {
    applyPrefs(current);
    notify();
  }
});

applyPrefs(current);
