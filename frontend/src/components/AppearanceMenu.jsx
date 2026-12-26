import React, { useEffect, useRef, useState } from 'react';
import {
  ACCENTS, DENSITIES, FONTS, MOTIONS, RADII, THEMES,
  resetPrefs, resolveTheme, setPrefs, usePrefs,
} from '../theme/prefs';

const Icon = ({ d, size = 16 }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    {d}
  </svg>
);

const SunIcon = () => (
  <Icon d={<><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41" /></>} />
);
const MoonIcon = () => <Icon d={<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />} />;
const PaletteIcon = () => (
  <Icon d={<><circle cx="13.5" cy="6.5" r="1" /><circle cx="17.5" cy="10.5" r="1" /><circle cx="8.5" cy="7.5" r="1" /><circle cx="6.5" cy="12.5" r="1" /><path d="M12 2a10 10 0 0 0 0 20c.93 0 1.5-.75 1.5-1.5 0-.39-.15-.74-.39-1.01-.24-.27-.38-.62-.38-.99 0-.83.67-1.5 1.5-1.5H16a6 6 0 0 0 6-6c0-4.97-4.48-9-10-9z" /></>} />
);
const CheckIcon = () => <Icon size={13} d={<path d="M20 6 9 17l-5-5" />} />;

/** One-click light/dark switch. From "black" or "dark" it goes to light, and back to dark. */
export function ThemeToggle() {
  const prefs = usePrefs();
  const isLight = resolveTheme(prefs.theme) === 'light';
  return (
    <button
      type="button"
      className="icon-btn"
      onClick={() => setPrefs({ theme: isLight ? 'dark' : 'light' })}
      title={isLight ? 'Switch to dark mode' : 'Switch to light mode'}
      aria-label={isLight ? 'Switch to dark mode' : 'Switch to light mode'}
    >
      {isLight ? <MoonIcon /> : <SunIcon />}
    </button>
  );
}

function Segmented({ label, value, options, onChange }) {
  return (
    <div className="appearance-field">
      <div className="appearance-label">{label}</div>
      <div className="segmented" role="radiogroup" aria-label={label}>
        {options.map((o) => (
          <button
            key={o.value}
            type="button"
            role="radio"
            aria-checked={value === o.value}
            className={value === o.value ? 'is-active' : ''}
            onClick={() => onChange(o.value)}
          >
            {o.label}
          </button>
        ))}
      </div>
    </div>
  );
}

export default function AppearanceMenu() {
  const prefs = usePrefs();
  const [open, setOpen] = useState(false);
  const rootRef = useRef(null);

  // Close on outside click or Escape
  useEffect(() => {
    if (!open) return;
    const onPointer = (e) => !rootRef.current?.contains(e.target) && setOpen(false);
    const onKey = (e) => e.key === 'Escape' && setOpen(false);
    document.addEventListener('pointerdown', onPointer);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('pointerdown', onPointer);
      document.removeEventListener('keydown', onKey);
    };
  }, [open]);

  return (
    <div className="appearance" ref={rootRef}>
      <button
        type="button"
        className="icon-btn"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        aria-haspopup="dialog"
        title="Appearance"
        aria-label="Appearance settings"
      >
        <PaletteIcon />
        <span className="accent-dot" style={{ background: ACCENTS[prefs.accent].main }} />
      </button>

      {open && (
        <div className="appearance-panel" role="dialog" aria-label="Appearance">
          <div className="appearance-title"><PaletteIcon /> Appearance</div>

          <div className="theme-grid" role="radiogroup" aria-label="Theme">
            {THEMES.map((t) => (
              <button
                key={t.value}
                type="button"
                role="radio"
                aria-checked={prefs.theme === t.value}
                className={`theme-tile ${prefs.theme === t.value ? 'is-active' : ''}`}
                onClick={() => setPrefs({ theme: t.value })}
              >
                <span className="theme-swatch" style={{ background: t.swatch }} />
                {t.label}
              </button>
            ))}
          </div>

          <div className="appearance-field">
            <div className="appearance-label">Accent</div>
            <div className="accent-row" role="radiogroup" aria-label="Accent color">
              {Object.entries(ACCENTS).map(([key, a]) => (
                <button
                  key={key}
                  type="button"
                  role="radio"
                  aria-checked={prefs.accent === key}
                  aria-label={a.name}
                  title={a.name}
                  className={`accent-swatch ${prefs.accent === key ? 'is-active' : ''}`}
                  style={{ background: `linear-gradient(135deg, ${a.glow}, ${a.main})` }}
                  onClick={() => setPrefs({ accent: key })}
                >
                  {prefs.accent === key && <CheckIcon />}
                </button>
              ))}
            </div>
          </div>

          <div className="appearance-two-col">
            <Segmented label="Density" value={prefs.density} options={DENSITIES}
              onChange={(density) => setPrefs({ density })} />
            <Segmented label="Corners" value={prefs.radius} options={RADII}
              onChange={(radius) => setPrefs({ radius })} />
          </div>

          <Segmented
            label="Font"
            value={prefs.font}
            options={Object.entries(FONTS).map(([value, f]) => ({ value, label: f.name }))}
            onChange={(font) => setPrefs({ font })}
          />

          <Segmented label="Motion" value={prefs.motion} options={MOTIONS}
            onChange={(motion) => setPrefs({ motion })} />

          <button type="button" className="appearance-reset" onClick={resetPrefs}>
            Reset to defaults
          </button>
        </div>
      )}
    </div>
  );
}
