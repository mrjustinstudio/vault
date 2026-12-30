from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # THEVAULT_, not VAULT_: HashiCorp Vault's tools read VAULT_* variables.
    model_config = SettingsConfigDict(env_prefix="THEVAULT_", env_file=".env", extra="ignore")

    data_dir: Path = Path("./data")
    host: str = "0.0.0.0"
    # 6809, a nod to the Motorola 6809 (Arcadarr sits on 6502).
    port: int = 6809
    log_level: str = "INFO"
    # Reverse proxies whose X-Forwarded-For / -Proto headers are believed
    # (comma-separated, or "*"). Behind one, this is what gives the sign-in
    # limit the visitor's real address and marks the session cookie Secure
    # over HTTPS. A proxy in front of a Docker container usually connects
    # from the bridge network (172.16.0.0/12).
    trusted_proxies: str = "127.0.0.1"
    # The first admin can only be created from the home network (or this
    # machine), so a fresh install facing the internet can't be claimed by
    # a stranger. Set to true to allow it from anywhere.
    allow_remote_setup: bool = False
    # The weekly data refresh. Tests turn it off.
    background_jobs: bool = True
    # How Wikimedia can reach whoever runs this copy (an email address or a
    # website). Its robot policy turns away downloads that don't say, so the
    # loader won't start without it. Only Wikimedia sees it.
    contact: str | None = None
    # The folder of No-Intro and Redump list files (.dat or .xml), read only.
    # On a server, point it at the same lists Arcadarr reads, mounted :ro.
    lists_dir: Path | None = None
    # Arcadarr, for "games on the server": its address (http://host:6502) and
    # its API key (Arcadarr's Settings > Security). The Vault only reads.
    arcadarr_url: str | None = None
    arcadarr_api_key: str | None = None
    # Requestarr, so "I want this" asks for the game there (its approvals and
    # limits apply). The key is a service key made in Requestarr's Settings.
    requestarr_url: str | None = None
    requestarr_api_key: str | None = None
    # IGDB, for game details, scores and pictures: a Twitch app's Client ID
    # and secret (dev.twitch.tv). Usually pasted on Settings > Connections.
    igdb_client_id: str | None = None
    igdb_client_secret: str | None = None
    # This site's own address (https://vault.example.com), for links in
    # requests. Optional.
    public_url: str | None = None
    # Serve the site under a sub-path behind a reverse proxy ("/vault" for
    # https://example.com/vault). Empty is the root. See urlbase.py.
    url_base: str = ""

    @property
    def db_path(self) -> Path:
        return self.data_dir / "vault.db"


settings = Settings()
