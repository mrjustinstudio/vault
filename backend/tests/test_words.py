"""The server's replies in each person's language (thevault/words.py)."""

import json

import pytest

from thevault import words
from thevault.words import LOCALES, VALUE, keys_in_code

LANGS = ("es", "fr", "de", "pt-BR")


def _values(text: str) -> set[str]:
    return set(VALUE.findall(text))


@pytest.mark.parametrize("code", LANGS)
def test_each_file_has_every_word_and_the_same_values(code):
    keys = keys_in_code()
    have = json.loads((LOCALES / f"{code}.json").read_text(encoding="utf-8"))
    assert sorted(k for k in keys if not have.get(k)) == []
    assert sorted(k for k in have if k not in keys) == []
    for key, value in have.items():
        if "|" in key:
            one, other = key.split("|")
            assert set(value) >= {"one", "other"}, key
            for form, text in value.items():
                english = one if form == "one" else other
                assert _values(text) <= _values(english), (code, key, form)
                assert _values(text) >= _values(english) - {"n"}, (code, key, form)
        else:
            assert _values(value) == _values(key), (code, key)


def test_the_file_for_a_language():
    assert words.file_for(None) is None
    assert words.file_for("en-GB") is None
    assert words.file_for("es-MX") == "es"
    assert words.file_for("pt") == "pt-BR"
    assert words.file_for("pt-PT") == "pt-BR"
    assert words.file_for("ja") is None


def test_the_header_gives_the_first_language():
    assert words.from_header("fr-CA,fr;q=0.9,en;q=0.8") == "fr-CA"
    assert words.from_header("") is None
    assert words.from_header("not a language!") is None


def test_values_are_filled_in():
    token = words.LANGUAGE.set("es")
    try:
        assert words.tr("Requestarr has no profile named {name}.", name="Kid") == (
            "Requestarr no tiene ningún perfil llamado Kid."
        )
    finally:
        words.LANGUAGE.reset(token)


def test_plurals_follow_the_language():
    token = words.LANGUAGE.set("fr")
    try:
        zero = words.tr_n(
            0,
            "Too many wrong passwords. Try again in {n} minute.",
            "Too many wrong passwords. Try again in {n} minutes.",
        )
        assert zero == "Trop de mots de passe erronés. Réessayez dans 0 minute."
    finally:
        words.LANGUAGE.reset(token)
    assert words.tr_n(
        0,
        "Too many wrong passwords. Try again in {n} minute.",
        "Too many wrong passwords. Try again in {n} minutes.",
    ).endswith("0 minutes.")


def test_replies_come_in_the_language_asked_for(admin_client):
    def detail(lang):
        r = admin_client.get("/api/consoles/atlantis/games", headers={"Accept-Language": lang})
        assert r.status_code == 404
        return r.json()["detail"]

    assert detail("en-US") == "No such console."
    assert detail("es-ES,es;q=0.9") == "No existe esa consola."
    assert detail("de") == "Diese Konsole gibt es nicht."
    assert detail("pt-BR") == "Esse console não existe."
    assert detail("ja") == "No such console."


def test_a_reply_in_french(admin_client):
    r = admin_client.post(
        "/api/auth/password",
        json={"current_password": "wrong", "new_password": "a much longer password 2"},
        headers={"Accept-Language": "fr"},
    )
    assert r.status_code == 400
    assert r.json()["detail"] == "Votre mot de passe actuel n'est pas le bon."


def test_background_work_keeps_english(admin_client):
    # Nothing outside a request has a language: stored words stay English.
    assert words.LANGUAGE.get() is None
    assert words.tr("No such game.") == "No such game."
