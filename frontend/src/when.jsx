import { formatMoment, formatWhen } from './format.js';

// A moment on a page: "2 hours ago" under a day away, the date and time
// otherwise, with the exact time on hover either way.
export default function When({ value, fallback = '' }) {
  const text = formatWhen(value);
  if (!text) return fallback;
  return (
    <time dateTime={new Date(value).toISOString()} title={formatMoment(value)}>
      {text}
    </time>
  );
}
