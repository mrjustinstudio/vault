import { N, labels, t } from './i18n.js';

// The words for each System > Events code. The server keeps a code for each
// event ("user.add") and the name it was done to; the sentence is made here,
// in the reader's language.

const SAYS = labels({
  'setup.admin': N('{who} set up The Vault and became its first admin.'),
  'account.password': N('{who} changed their password.'),
  'account.sign_out_everywhere': N('{who} signed out everywhere.'),
  'account.delete': N('Someone deleted their own profile.'),
  'account.import': N('{who} added games from a file ({target} new).'),
  'user.add': N('{who} added the user {target}.'),
  'user.make_admin': N('{who} made {target} an admin.'),
  'user.make_user': N('{who} made {target} a user, not an admin.'),
  'user.turn_off': N('{who} turned off {target}.'),
  'user.turn_on': N('{who} turned on {target}.'),
  'user.link': N('{who} linked {target} to their Requestarr profile.'),
  'user.unlink': N('{who} unlinked {target} from Requestarr.'),
  'user.reset_password': N('{who} gave {target} a temporary password.'),
  'user.remove': N('{who} removed a user.'),
  'settings.save': N('{who} changed the settings ({target}).'),
  'connection.save': N('{who} saved the {target} connection.'),
  'connection.remove': N('{who} removed the {target} connection.'),
  'connection.contact': N('{who} saved the Wikimedia contact.'),
  'key.add': N('{who} made the API key {target}.'),
  'key.remove': N('{who} removed the API key {target}.'),
  'backup.make': N('{who} made the backup {target}.'),
  'backup.download': N('{who} downloaded the backup {target}.'),
  'backup.upload': N('{who} uploaded the backup {target}.'),
  'backup.delete': N('{who} deleted the backup {target}.'),
  'backup.restore': N('{who} restored the backup {target}.'),
  'data.refresh': N('{who} started reading {target}.'),
  'pictures.on': N('{who} turned IGDB pictures on.'),
  'pictures.off': N('{who} turned IGDB pictures off.'),
  'logs.clear': N('{who} emptied the on-screen log.'),
  'system.restart': N('{who} restarted The Vault.'),
});

// The data sources a "started reading" event names.
const SOURCES = labels({
  games: N('the game lists'),
  reference: 'Wikipedia',
  library: N("Arcadarr's library"),
  igdb: 'IGDB',
});

export function eventText(e) {
  const who = e.who || t('A removed user');
  let target = e.target;
  if (e.action.startsWith('user.') && !target) target = t('a removed user');
  if (e.action === 'data.refresh') target = SOURCES[target] || target;
  const says = SAYS[e.action];
  return says ? t(says, { who, target }) : `${who}: ${e.action}`;
}
