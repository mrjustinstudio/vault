// How a request made through Requestarr stands, in a word for lists and in
// full for the game page.
import { N, labels, t } from './i18n.js';

export const REQUEST_TAG = labels({
  pending: N('Asked'),
  approved: N('Approved'),
  downloading: N('Downloading'),
  available: N('Arrived'),
  declined: N('Declined'),
  failed: N('Failed'),
});

export function requestLines(req) {
  if (!req) return [];
  const { status, note } = req;
  const said = {
    pending: t('Asked for in Requestarr. Waiting for approval.'),
    approved: t('Requestarr approved it. Arcadarr will look for it.'),
    downloading: t('Downloading now.'),
    available: t("It's on the server now."),
    declined: note ? t('Requestarr declined it: {note}', { note }) : t('Requestarr declined it.'),
    failed: note
      ? t("Approved, but Requestarr couldn't pass it to Arcadarr: {note}", { note })
      : t("Approved, but Requestarr couldn't pass it to Arcadarr."),
  }[status];
  const lines = said ? [said] : [];
  if (note && status !== 'declined' && status !== 'failed') lines.push(note);
  return lines;
}
