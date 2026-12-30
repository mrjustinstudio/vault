// Small wrapper around fetch for The Vault's own API. Errors carry the
// server's plain-language message so pages can show it as is.

import { withBase } from './base.js';
import { N, currentLanguage, t } from './i18n.js';

export class ApiError extends Error {
  // `details` is the technical text an error card hides under "Show details".
  constructor(status, message, details = null) {
    super(message);
    this.status = status;
    this.details = details;
  }
}

// Whether The Vault's own server answers: 'offline' when a request can't
// reach it (or the proxy in front says it's down), 'online' when one does.
// The connection banner listens.
export const connection = new EventTarget();
let reachable = true;

function report(ok) {
  if (ok === reachable) return;
  reachable = ok;
  connection.dispatchEvent(new Event(ok ? 'online' : 'offline'));
}

export const CANT_REACH = N("Can't reach The Vault's server. Check your connection; The Vault keeps trying.");

async function send(path, init) {
  let res;
  try {
    res = await fetch(withBase(`/api${path}`), init);
  } catch (e) {
    report(false);
    throw new ApiError(0, t(CANT_REACH), e && e.message ? e.message : null);
  }
  // A proxy in front answering 502 or 504 means The Vault itself is away:
  // the same as not reaching it, so pages read again when it's back.
  if (res.status === 502 || res.status === 504) {
    report(false);
    throw new ApiError(0, t(CANT_REACH), `HTTP ${res.status} from the proxy in front of The Vault`);
  }
  report(true);
  return read(res);
}

// Asks the open health check; the banner calls it while the server is away.
export async function healthy() {
  try {
    const res = await fetch(withBase('/api/system/health'), { credentials: 'same-origin' });
    report(res.status !== 502 && res.status !== 504);
    return res.ok;
  } catch {
    report(false);
    return false;
  }
}

// After Restart: whether The Vault answers, and the boot id of the process
// that does (/system/status; null when it says to sign in again). A proxy's
// error page or no answer is "not up".
export async function bootNow() {
  try {
    const res = await fetch(withBase('/api/system/status'), { credentials: 'same-origin', cache: 'no-store' });
    if (res.status === 401 || res.status === 403) {
      report(true);
      return { up: true, boot: null };
    }
    if (!res.ok) {
      report(res.status !== 502 && res.status !== 504);
      return { up: false, boot: null };
    }
    report(true);
    const body = await res.json().catch(() => ({}));
    return { up: true, boot: typeof body?.boot === 'string' ? body.boot : null };
  } catch {
    report(false);
    return { up: false, boot: null };
  }
}

export async function api(path, { method = 'GET', body } = {}) {
  // The server answers in the language the pages are in.
  const init = { method, credentials: 'same-origin', headers: { 'Accept-Language': currentLanguage() } };
  if (body !== undefined) {
    init.headers['Content-Type'] = 'application/json';
    init.body = JSON.stringify(body);
  }
  return send(path, init);
}

// Send a file as the request body, as is (a backup to restore).
export async function apiUpload(path, file) {
  return send(path, {
    method: 'POST',
    credentials: 'same-origin',
    headers: { 'Content-Type': file.type || 'application/zip', 'Accept-Language': currentLanguage() },
    body: file,
  });
}

async function read(res) {
  if (res.status === 204) return null;
  let data;
  try {
    data = await res.json();
  } catch {
    data = null;
  }
  if (!res.ok) {
    const detail = data && data.detail;
    let message;
    if (typeof detail === 'string') message = detail;
    else if (Array.isArray(detail)) message = t('Please check what you typed.');
    else message = t('Something went wrong on the server. Try again in a moment.');
    throw new ApiError(res.status, message, typeof detail === 'string' ? null : `HTTP ${res.status}`);
  }
  return data;
}
