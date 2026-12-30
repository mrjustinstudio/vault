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
(0.9.x until a stable 0.10 is out; 0.9.1 was such a fix). The Vault is in beta (0.x), so please
stay on the newest version of the one you run.

## Good to know when you run it

- Everything but the health check needs a signed-in profile, the API description included.
- The first admin needs the one-time setup code The Vault writes to its log (and to
  `setup-code.txt` in the data folder) on a fresh install, so only someone who can read the
  server's log or files can claim it. It can only be made from the home network unless
  `THEVAULT_ALLOW_REMOTE_SETUP=true`. A wrong code counts like a wrong password.
- Saved keys and secrets are never sent back by the API or written to the logs.
- Forwarded addresses (`X-Forwarded-For`) are believed only from `THEVAULT_TRUSTED_PROXIES`. Set
  it to your reverse proxy's own address, not a whole Docker range; the log warns about a wide
  one (see the README).
- The Docker image runs as `PUID:PGID`, never as root. It starts as root only to give `/data` to
  that user.
