# Security

## Reporting a problem

Please don't report security problems in public issues. Report them privately, either way:

- On GitHub: the repository's **Security** tab, then **Report a vulnerability**.
- By email to **hello@mrjustin.studio**.

Please include:

1. What the problem is, and what someone could do with it.
2. The steps to show it, and The Vault version (Settings shows it, or the image tag you run).
3. How you'd like to be credited, if at all.

You'll get an answer within a week. Once a fix is out, the release notes say what was fixed and
thank you, unless you'd rather not be named.

## Supported versions

Security fixes go to the newest release, and to the version the `latest` image tag points to
(0.9.x until 0.10.0 is out, then 0.10.x; 0.9.1 was such a fix). The Vault is in beta (0.x), so
please stay on the newest version of the one you run.

## Good to know when you run it

- Everything but the health check needs a signed-in profile, the API description included.
- The first admin needs the one-time setup code The Vault writes to its log (and to
  `setup-code.txt` in the data folder) on a fresh install, so only someone who can read the
  server's log or files can claim it. It can only be made from the home network unless
  `THEVAULT_ALLOW_REMOTE_SETUP=true`. A wrong code counts like a wrong password.
- Saved keys and secrets are never sent back by the API or written to the logs. API keys are
  shown once and kept only as a SHA-256 hash and their first few letters.
- Each sign-in is kept on the server, so signing out ends it there, even for a copied cookie or
  phone token. My account > Where you're signed in lists every browser and phone and signs any of
  them out; changing or resetting a password signs out everywhere. Updating from 0.9 signs
  everyone out once.
- A request body over 1 MB is refused (413) before it's read. Only uploading a backup, a
  game-list file and saving an imported list take more (2 GB, 48 MB and 16 MB).
- Changes sent with the sign-in cookie from another site's page, including another address on the
  same parent domain, are refused.
- The phone app talks only to the server you give it, over https, or plain http to a home
  address only (a private IP address, a `.local` name or a name with no dot). It keeps its
  sign-in in the phone's secure storage. On an iPhone it asks once to use the home network, for a
  server on it; saying no stops the app reaching a server on the home network, even through a
  web name, while from outside the home it still works. It asks for nothing else.
- Forwarded addresses (`X-Forwarded-For`) are believed only from `THEVAULT_TRUSTED_PROXIES`. Set
  it to your reverse proxy's own address, not a whole Docker range; the log warns about a wide
  one (see the README).
- The Docker image runs as `PUID:PGID`, never as root. It starts as root only to give `/data` to
  that user.
