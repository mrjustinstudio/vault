import { THEME_CHOICES } from './theme.js';
import { t } from './i18n.js';

// Light or dark on this device: System (the default), Light or Dark. It
// switches at once, so there's nothing to save. On My account for everyone,
// and on Settings > General for the admin.
export default function ThemeChoice({ choice, onChange, heading: Heading = 'h3', headingClass = 'font-medium' }) {
  return (
    <section className="card space-y-3" aria-labelledby="appearance">
      <Heading id="appearance" className={headingClass}>
        {t('Appearance')}
      </Heading>
      <p className="text-sm text-muted">{t('Kept on this device.')}</p>
      <fieldset className="space-y-1">
        <legend className="sr-only">{t('Appearance')}</legend>
        {THEME_CHOICES.map((c) => (
          <label key={c.id} className="flex items-start gap-3 py-1 text-sm">
            <input
              type="radio"
              name="theme-choice"
              value={c.id}
              className="mt-1"
              checked={choice === c.id}
              onChange={() => onChange(c.id)}
            />
            <span>
              <span className="font-medium">{t(c.label)}</span>
              <span className="block text-muted">{t(c.blurb)}</span>
            </span>
          </label>
        ))}
      </fieldset>
    </section>
  );
}
