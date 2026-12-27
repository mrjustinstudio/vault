// Small wrapper around fetch for The Vault's own API. Errors carry the
// server's plain-language message so pages can show it as is.

export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

export async function api(path, { method = 'GET', body } = {}) {
  const init = { method, credentials: 'same-origin', headers: {} };
  if (body !== undefined) {
    init.headers['Content-Type'] = 'application/json';
    init.body = JSON.stringify(body);
  }
  const res = await fetch(`/api${path}`, init);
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
    else if (Array.isArray(detail)) message = 'Please check what you typed.';
    else message = `Something went wrong (${res.status}).`;
    throw new ApiError(res.status, message);
  }
  return data;
}
