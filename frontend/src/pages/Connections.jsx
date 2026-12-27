import { useEffect, useRef, useState } from 'react';
import { api } from '../api.js';
import { RequestarrCard } from './DataCard.jsx';

// Settings > Connections: Arcadarr's and Requestarr's address and key, the
// Twitch app IGDB needs, and the contact Wikimedia asks for. A saved connection shows read-only, with
// Edit to change it. Keys are checked before they're kept and never come
// back to the page; it only learns whether one is saved.

const SERVICES = [
  {
    id: 'arcadarr',
    name: 'Arcadarr',
    example: 'http://192.168.1.10:6502',
    keyLabel: "Arcadarr's API key",
    keyShort: 'API key',
    help: "Which games are on the server. The key is on Arcadarr's Settings > Security page. The Vault only reads Arcadarr, never changes it.",
  },
  {
    id: 'requestarr',
    name: 'Requestarr',
    example: 'http://192.168.1.10:7979',
    keyLabel: "Requestarr's service key",
    keyShort: 'Service key',
    help: '“I want this” asks Requestarr for the game. Make a service key for The Vault in Requestarr’s Settings.',
  },
  {
    id: 'igdb',
    name: 'IGDB (Twitch)',
    // A Client ID and secret instead of an address and key.
    idField: 'client_id',
    idLabel: 'Client ID',
    idType: 'text',
    keyField: 'client_secret',
    example: 'The Client ID from dev.twitch.tv',
    keyLabel: 'Client secret',
    keyShort: 'Client secret',
    keyWord: 'secret',
    help: 'Game details, scores, covers and screenshots come from IGDB. Paste the Client ID and secret of a Twitch app (dev.twitch.tv > Your Console > Applications); the one made for Arcadarr works too. Twitch only shows a secret once: “New Secret” there replaces it for every app using it.',
  },
];

const FROM = { env: "from the server's settings file" };

// Where a saved key lives; the key itself never comes back to the page.
const keyLine = (conn) => {
  if (!conn.key_set) return 'Not set';
  return conn.key_from === 'env' ? "In the server's settings file (hidden)" : 'Saved (hidden)';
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
  const idLabel = service.idLabel || `${service.name}'s address`;
  const saved = conn[idField] || '';
  const savedFrom = conn[`${idField}_from`];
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
    const what = service.idField ? 'Client ID and secret' : 'address and key';
    if (!window.confirm(`Remove ${service.name}'s ${what} from this page?`)) return;
    try {
      const body = await api(`/connections/${service.id}`, { method: 'DELETE' });
      const left = body[service.id];
      setUrl(left[idField] || '');
      setKey('');
      setResult({ ok: true, text: 'Removed.' });
      onSaved(body);
      if (!left[idField] && !left.key_set) setEditing(true);
    } catch (err) {
      setResult({ ok: false, text: err.message });
    }
  };

  const titleId = `conn-${service.id}`;
  const removable = savedFrom === 'page' || conn.key_from === 'page';
  return (
    <section className="card space-y-3" aria-labelledby={titleId}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 id={titleId} className="font-medium">
          {service.name}
        </h3>
        {!editing && (
          <div className="flex flex-wrap gap-2">
            <button ref={focus.edit} type="button" className="btn-quiet" aria-label={`Edit ${service.name}`} onClick={open}>
              Edit
            </button>
            {removable && (
              <button type="button" className="btn-quiet" aria-label={`Remove ${service.name}`} onClick={forget}>
                Remove
              </button>
            )}
          </div>
        )}
      </div>
      <p className="text-sm text-muted">{service.help}</p>
      {!editing && (
        <dl className="space-y-1 text-sm">
          <Fact label={service.idLabel || 'Address'}>
            {saved || 'Not set'}
            {saved && savedFrom === 'env' && <span className="text-muted"> ({FROM.env})</span>}
          </Fact>
          <Fact label={service.keyShort}>{keyLine(conn)}</Fact>
        </dl>
      )}
      {editing && (
        <form onSubmit={save} className="space-y-2" aria-label={`${service.name} connection`}>
          <label className="block text-sm">
            {idLabel}
            <input ref={focus.field} className="field mt-1" type={service.idType || 'url'}
              inputMode={service.idType || 'url'} autoComplete="off" spellCheck={false}
              placeholder={service.example} value={url} onChange={(e) => setUrl(e.target.value)} />
          </label>
          <label className="block text-sm">
            {service.keyLabel}
            <input className="field mt-1" type="password" autoComplete="off" spellCheck={false}
              placeholder={conn.key_set ? 'Saved. Paste a new one to change it' : `Paste the ${service.keyWord || 'key'}`}
              value={key} onChange={(e) => setKey(e.target.value)} />
          </label>
          <Result result={result} />
          <div className="flex flex-wrap gap-2">
            <button className="btn" disabled={busy || !(url || saved) || !(key || conn.key_set)}>
              {busy ? 'Checking…' : 'Check and save'}
            </button>
            {isSaved && (
              <button type="button" className="btn-quiet" onClick={close}>
                Cancel
              </button>
            )}
          </div>
        </form>
      )}
      {!editing && <Result result={result} />}
    </section>
  );
}

function ContactCard({ contact, onSaved }) {
  const isSaved = Boolean(contact.value);
  const [editing, setEditing] = useState(!isSaved);
  const [value, setValue] = useState(contact.value || '');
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
      setResult({ ok: true, text: body.contact.value ? 'Saved.' : 'Cleared.' });
      if (body.contact.value) {
        focus.opened.current = true;
        setEditing(false);
      }
    } catch (err) {
      setResult({ ok: false, text: err.message });
    }
  };

  const remove = async () => {
    if (!window.confirm('Remove the contact for Wikimedia from this page?')) return;
    try {
      const body = await send('');
      setResult({ ok: true, text: 'Removed.' });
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
        <h3 id="conn-contact" className="font-medium">
          Contact for Wikimedia
        </h3>
        {!editing && (
          <div className="flex flex-wrap gap-2">
            <button ref={focus.edit} type="button" className="btn-quiet" aria-label="Edit the contact for Wikimedia"
              onClick={open}>
              Edit
            </button>
            {contact.from === 'page' && (
              <button type="button" className="btn-quiet" aria-label="Remove the contact for Wikimedia" onClick={remove}>
                Remove
              </button>
            )}
          </div>
        )}
      </div>
      <p className="text-sm text-muted">
        Wikimedia asks every download to say how to reach whoever runs this copy. Only Wikimedia sees it, when consoles
        and companies load.
      </p>
      {!editing && (
        <dl className="space-y-1 text-sm">
          <Fact label="Email or website">
            {contact.value}
            {contact.from === 'env' && <span className="text-muted"> ({FROM.env})</span>}
          </Fact>
        </dl>
      )}
      {editing && (
        <form onSubmit={save} className="space-y-2" aria-label="Contact for Wikimedia">
          <label className="block text-sm">
            Email address or website
            <input ref={focus.field} className="field mt-1" type="text" inputMode="email" autoComplete="off"
              value={value} onChange={(e) => setValue(e.target.value)} />
          </label>
          <Result result={result} />
          <div className="flex flex-wrap gap-2">
            <button className="btn">Save</button>
            {isSaved && (
              <button
                type="button"
                className="btn-quiet"
                onClick={() => {
                  focus.opened.current = true;
                  setEditing(false);
                }}
              >
                Cancel
              </button>
            )}
          </div>
        </form>
      )}
      {!editing && <Result result={result} />}
    </section>
  );
}

export default function Connections({ onChange = () => {} }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    api('/connections')
      .then(setData)
      .catch((err) => setError(err.message));
  }, []);

  const saved = (body) => {
    setData(body);
    onChange();
  };

  if (error) {
    return (
      <p role="alert" className="card text-sm text-danger">
        {error}
      </p>
    );
  }
  if (!data) return <p className="text-sm text-muted">Loading…</p>;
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
