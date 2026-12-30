import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../api.js';
import { ErrorCard, Loading } from '../states.jsx';
import { RequestarrCard } from './DataCard.jsx';
import { useConfirm } from '../useConfirm.jsx';
import { N, labels, t } from '../i18n.js';

// Settings > Connections: Arcadarr's and Requestarr's address and key, the
// Twitch app IGDB needs, and the contact Wikimedia asks for. A saved connection shows read-only, with
// Edit to change it. Keys are checked before they're kept and never come
// back to the page; it only learns whether one is saved.
// The services' words are marked with N() and translated where drawn.

const SERVICES = [
  {
    id: 'arcadarr',
    name: 'Arcadarr',
    example: 'http://192.168.1.10:6502',
    keyLabel: N("Arcadarr's API key"),
    keyShort: N('API key'),
    help: N("Which games are on the server. The key is on Arcadarr's Settings > Security page. The Vault only reads Arcadarr, never changes it."),
  },
  {
    id: 'requestarr',
    name: 'Requestarr',
    example: 'http://192.168.1.10:7979',
    keyLabel: N("Requestarr's service key"),
    keyShort: N('Service key'),
    help: N('“I want this” asks Requestarr for the game. Make a service key for The Vault in Requestarr’s Settings.'),
  },
  {
    id: 'igdb',
    name: 'IGDB (Twitch)',
    // A Client ID and secret instead of an address and key.
    idField: 'client_id',
    idLabel: N('Client ID'),
    idType: 'text',
    keyField: 'client_secret',
    example: N('The Client ID from dev.twitch.tv'),
    keyLabel: N('Client secret'),
    keyShort: N('Client secret'),
    paste: N('Paste the secret'),
    help: N('Game details, scores, covers and screenshots come from IGDB. Paste the Client ID and secret of a Twitch app (dev.twitch.tv > Your Console > Applications); the one made for Arcadarr works too. Twitch only shows a secret once: “New Secret” there replaces it for every app using it.'),
  },
];

const FROM = labels({ env: N("from the server's settings file") });

// Where a saved key lives; the key itself never comes back to the page.
const keyLine = (conn) => {
  if (!conn.key_set) return t('Not set');
  return conn.key_from === 'env' ? t("In the server's settings file (hidden)") : t('Saved (hidden)');
};

function Result({ result }) {
  if (!result) return null;
  return (
    <p role={result.ok ? 'status' : 'alert'} className={`text-sm ${result.ok ? 'text-ok' : 'text-danger'}`}>
      {result.text}
    </p>
  );
}

// A saved value, read-only: what it is and where it came from.
function Fact({ label, children }) {
  return (
    <div className="grid gap-x-4 sm:grid-cols-[9rem_1fr]">
      <dt className="text-muted">{label}</dt>
      <dd className="min-w-0 break-all">{children}</dd>
    </div>
  );
}

// Moves focus to the first box when a form opens, and back to the Edit
// button when it closes, so a keyboard never loses its place.
function useEditFocus(editing) {
  const field = useRef(null);
  const edit = useRef(null);
  const opened = useRef(false);
  useEffect(() => {
    if (!opened.current) return;
    (editing ? field : edit).current?.focus();
  }, [editing]);
  return { field, edit, opened };
}

function ServiceCard({ service, conn, onSaved }) {
  // Arcadarr and Requestarr have an address and a key; IGDB a Client ID and a secret.
  const idField = service.idField || 'url';
  const keyField = service.keyField || 'api_key';
  const idLabel = service.idLabel ? t(service.idLabel) : t("{name}'s address", { name: service.name });
  const saved = conn[idField] || '';
  const savedFrom = conn[`${idField}_from`];
  const [confirm, dialog] = useConfirm();
  const isSaved = Boolean(saved || conn.key_set);
  const [editing, setEditing] = useState(!isSaved);
  const [url, setUrl] = useState(saved);
  const [key, setKey] = useState('');
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  const focus = useEditFocus(editing);

  const open = () => {
    focus.opened.current = true;
    setUrl(saved);
    setKey('');
    setResult(null);
    setEditing(true);
  };

  const close = () => {
    focus.opened.current = true;
    setKey('');
    setEditing(false);
  };

  const save = async (e) => {
    e.preventDefault();
    setBusy(true);
    setResult(null);
    try {
      const body = await api(`/connections/${service.id}`, { method: 'PUT', body: { [idField]: url, [keyField]: key } });
      setResult({ ok: true, text: body.detail });
      onSaved(body);
      close();
    } catch (err) {
      setResult({ ok: false, text: err.message });
    } finally {
      setBusy(false);
    }
  };

  const forget = async () => {
    const name = service.name;
    const yes = await confirm({
      title: service.idField ? t("Remove {name}'s Client ID and secret?", { name }) : t("Remove {name}'s address and key?", { name }),
      text: t("The Vault stops using {name} until they're added again. Nothing changes in {name} itself.", { name }),
      action: t('Remove'),
    });
    if (!yes) return;
    try {
      const body = await api(`/connections/${service.id}`, { method: 'DELETE' });
      const left = body[service.id];
      setUrl(left[idField] || '');
      setKey('');
      setResult({ ok: true, text: t('Removed.') });
      onSaved(body);
      if (!left[idField] && !left.key_set) setEditing(true);
    } catch (err) {
      setResult({ ok: false, text: err.message });
    }
  };

  // A saved key goes only to the address it was saved with (the server
  // checks too): a new address needs the key pasted again.
  const bare = (text) => (text || '').trim().replace(/\/+$/, '');
  const moved = !service.idField && conn.key_set && Boolean(saved) && bare(url) !== bare(saved);
  const titleId = `conn-${service.id}`;
  const removable = savedFrom === 'page' || conn.key_from === 'page';
  return (
    <section className="card space-y-3" aria-labelledby={titleId}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id={titleId} className="font-medium">
          {service.name}
        </h2>
        {!editing && (
          <div className="flex flex-wrap gap-2">
            <button ref={focus.edit} type="button" className="btn-quiet" aria-label={t('Edit {name}', { name: service.name })} onClick={open}>
              {t('Edit')}
            </button>
            {removable && (
              <button type="button" className="btn-quiet" aria-label={t('Remove {name}', { name: service.name })} onClick={forget}>
                {t('Remove')}
              </button>
            )}
          </div>
        )}
      </div>
      <p className="text-sm text-muted">{t(service.help)}</p>
      {!editing && (
        <dl className="space-y-1 text-sm">
          <Fact label={service.idLabel ? t(service.idLabel) : t('Address')}>
            {saved || t('Not set')}
            {saved && savedFrom === 'env' && <span className="text-muted"> ({FROM.env})</span>}
          </Fact>
          <Fact label={t(service.keyShort)}>{keyLine(conn)}</Fact>
        </dl>
      )}
      {editing && (
        <form onSubmit={save} className="space-y-2" aria-label={t('{name} connection', { name: service.name })}>
          <label className="block text-sm">
            {idLabel}
            <input ref={focus.field} className="field mt-1" type={service.idType || 'url'}
              inputMode={service.idType || 'url'} autoComplete="off" spellCheck={false}
              placeholder={t(service.example)} value={url} onChange={(e) => setUrl(e.target.value)} />
          </label>
          <label className="block text-sm">
            {t(service.keyLabel)}
            <input className="field mt-1" type="password" autoComplete="off" spellCheck={false}
              placeholder={moved ? t('Paste the key again') : conn.key_set ? t('Saved. Paste a new one to change it') : service.paste ? t(service.paste) : t('Paste the key')}
              value={key} onChange={(e) => setKey(e.target.value)} />
          </label>
          {moved && !key.trim() && (
            <p className="text-xs text-muted">{t('The address changed, so paste the key again. A saved key is only sent to the address it was saved with.')}</p>
          )}
          <Result result={result} />
          <div className="flex flex-wrap gap-2">
            <button className="btn" disabled={busy || !(url || saved) || !(key.trim() || (conn.key_set && !moved))}>
              {busy ? t('Saving…') : t('Save')}
            </button>
            {isSaved && (
              <button type="button" className="btn-quiet" onClick={close}>
                {t('Cancel')}
              </button>
            )}
          </div>
        </form>
      )}
      {!editing && <Result result={result} />}
      {dialog}
    </section>
  );
}

function ContactCard({ contact, onSaved }) {
  const isSaved = Boolean(contact.value);
  const [editing, setEditing] = useState(!isSaved);
  const [value, setValue] = useState(contact.value || '');
  const [confirm, dialog] = useConfirm();
  const [result, setResult] = useState(null);
  const focus = useEditFocus(editing);

  const send = async (text) => {
    const body = await api('/connections/contact', { method: 'PUT', body: { contact: text } });
    setValue(body.contact.value || '');
    onSaved(body);
    return body;
  };

  const save = async (e) => {
    e.preventDefault();
    try {
      const body = await send(value);
      setResult({ ok: true, text: body.contact.value ? t('Saved.') : t('Cleared.') });
      if (body.contact.value) {
        focus.opened.current = true;
        setEditing(false);
      }
    } catch (err) {
      setResult({ ok: false, text: err.message });
    }
  };

  const remove = async () => {
    const yes = await confirm({
      title: t('Remove the contact for Wikimedia?'),
      text: t("Consoles, companies and series can't be loaded or refreshed until a contact is added again."),
      action: t('Remove'),
    });
    if (!yes) return;
    try {
      const body = await send('');
      setResult({ ok: true, text: t('Removed.') });
      if (!body.contact.value) setEditing(true);
    } catch (err) {
      setResult({ ok: false, text: err.message });
    }
  };

  const open = () => {
    focus.opened.current = true;
    setValue(contact.value || '');
    setResult(null);
    setEditing(true);
  };

  return (
    <section className="card space-y-3" aria-labelledby="conn-contact">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="conn-contact" className="font-medium">
          {t('Contact for Wikimedia')}
        </h2>
        {!editing && (
          <div className="flex flex-wrap gap-2">
            <button ref={focus.edit} type="button" className="btn-quiet" aria-label={t('Edit the contact for Wikimedia')}
              onClick={open}>
              {t('Edit')}
            </button>
            {contact.from === 'page' && (
              <button type="button" className="btn-quiet" aria-label={t('Remove the contact for Wikimedia')} onClick={remove}>
                {t('Remove')}
              </button>
            )}
          </div>
        )}
      </div>
      <p className="text-sm text-muted">
        {t('Wikimedia asks every download to say how to reach whoever runs this copy. Only Wikimedia sees it, when consoles and companies load.')}
      </p>
      {!editing && (
        <dl className="space-y-1 text-sm">
          <Fact label={t('Email or website')}>
            {contact.value}
            {contact.from === 'env' && <span className="text-muted"> ({FROM.env})</span>}
          </Fact>
        </dl>
      )}
      {editing && (
        <form onSubmit={save} className="space-y-2" aria-label={t('Contact for Wikimedia')}>
          <label className="block text-sm">
            {t('Email address or website')}
            <input ref={focus.field} className="field mt-1" type="text" inputMode="email" autoComplete="off"
              value={value} onChange={(e) => setValue(e.target.value)} />
          </label>
          <Result result={result} />
          <div className="flex flex-wrap gap-2">
            <button className="btn">{t('Save')}</button>
            {isSaved && (
              <button
                type="button"
                className="btn-quiet"
                onClick={() => {
                  focus.opened.current = true;
                  setEditing(false);
                }}
              >
                {t('Cancel')}
              </button>
            )}
          </div>
        </form>
      )}
      {!editing && <Result result={result} />}
      {dialog}
    </section>
  );
}

export default function Connections({ onChange = () => {} }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  const load = useCallback(
    () =>
      api('/connections')
        .then(setData)
        .catch((err) => setError(err.message)),
    [],
  );
  const retry = () => {
    setError(null);
    load();
  };

  useEffect(() => {
    load();
  }, [load]);

  const saved = (body) => {
    setData(body);
    onChange();
  };

  if (error) return <ErrorCard message={error} onRetry={retry} />;
  if (!data) return <Loading shape="card" count={4} />;
  return (
    <div className="space-y-4">
      {SERVICES.filter((s) => data[s.id]).map((s) => (
        <ServiceCard key={s.id} service={s} conn={data[s.id]} onSaved={saved} />
      ))}
      <RequestarrCard set={Boolean(data.requestarr.ready)} />
      <ContactCard contact={data.contact} onSaved={saved} />
    </div>
  );
}
