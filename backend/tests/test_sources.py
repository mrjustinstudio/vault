import httpx
import pytest

from thevault import __version__
from thevault.config import settings
from thevault.sources import commons, wikidata, wikipedia
from thevault.sources import http as net
from thevault.text import slugify


def test_cut_date_keeps_the_precision_wikidata_gives():
    assert wikidata.cut_date("+1983-07-15T00:00:00Z", "11") == "1983-07-15"
    assert wikidata.cut_date("1983-07-01T00:00:00Z", 10) == "1983-07"
    assert wikidata.cut_date("1983-01-01T00:00:00Z", 9) == "1983"
    assert wikidata.cut_date("1980-01-01T00:00:00Z", 8) is None  # a decade is too vague
    assert wikidata.cut_date("-0500-01-01T00:00:00Z", 9) is None
    assert wikidata.cut_date(None, 11) is None
    assert wikidata.cut_date("1983-07-15T00:00:00Z", "odd") == "1983-07-15"


def test_ids_and_file_names():
    assert wikidata.qid("http://www.wikidata.org/entity/Q8093") == "Q8093"
    assert wikidata.qid("https://example.com/Q1") is None
    assert wikidata.qid(None) is None
    uri = "http://commons.wikimedia.org/wiki/Special:FilePath/Atari%202600_Wood%204Sw.jpg"
    assert wikidata.commons_file(uri) == "Atari 2600 Wood 4Sw.jpg"
    assert wikidata.commons_file("http://example.com/x.jpg") is None


def test_literal_escapes_quotes():
    assert wikidata.literal('Say "hi"') == '"Say \\"hi\\""@en'


def test_earlier_date_wins_and_detail_breaks_ties():
    assert wikidata._earlier("1985-10-18", "1983-07-15") == "1983-07-15"
    assert wikidata._earlier("1983", "1983-07-15") == "1983-07-15"
    assert wikidata._earlier("1983-07", "1983") == "1983-07"
    assert wikidata._earlier(None, "1990") == "1990"
    assert wikidata._earlier("1990", None) == "1990"


def test_plain_text_from_commons_credits():
    assert commons.plain('<a href="x">Evan-Amos</a> &amp; <b>friends</b>') == "Evan-Amos & friends"
    assert commons.plain("") is None
    assert commons.plain("a" * 900, 10) == "a" * 10


def test_commons_links_are_web_links_only():
    cc = "https://creativecommons.org/licenses/by-sa/3.0"
    assert commons.web_url(cc) == cc
    assert commons.web_url("//creativecommons.org/publicdomain/zero/1.0/") == (
        "https://creativecommons.org/publicdomain/zero/1.0/"
    )
    assert commons.web_url("javascript:alert(1)") is None
    assert commons.web_url("data:text/html,hi") is None
    assert commons.web_url(None) is None


def test_first_paragraph():
    assert wikipedia.first_paragraph("\n\nOne.\n\nTwo.") == "One."
    assert wikipedia.first_paragraph(None) is None
    assert len(wikipedia.first_paragraph("x" * 5000)) == wikipedia.MAX_CHARS


def test_slugify():
    assert slugify("Pokémon: Red & Blue!") == "pokemon-red-blue"
    assert slugify("  ") == "item"


def test_requests_name_the_app_and_the_owners_contact(monkeypatch):
    seen = []

    def handler(request):
        seen.append(request.headers["User-Agent"])
        return httpx.Response(200, json={})

    net.TRANSPORT = httpx.MockTransport(handler)
    with net.client() as http:
        net.get_json(http, "https://en.wikipedia.org/w/api.php")
    assert seen == [
        f"TheVault/{__version__} (owner@example.invalid; self-hosted game reference site) httpx/{httpx.__version__}"
    ]
    # A contact can't break the header onto a second line.
    monkeypatch.setattr(settings, "contact", " a@b.example \n\r x ")
    assert net.contact() == "a@b.example x"
    monkeypatch.setattr(settings, "contact", "   ")
    assert net.contact() is None
    assert (
        net.user_agent()
        == f"TheVault/{__version__} (self-hosted game reference site) httpx/{httpx.__version__}"
    )


def test_the_robot_policy_refusal_is_named():
    refusal = httpx.Response(
        403, text="Please respect our robot policy https://w.wiki/4wJS when crawling us."
    )
    net.TRANSPORT = httpx.MockTransport(lambda request: refusal)
    with (
        net.client() as http,
        pytest.raises(net.SourceError, match="turned the request away under Wikimedia"),
    ):
        net.get(http, "https://query.wikidata.org/sparql")


def test_busy_servers_are_retried_after_the_wait_they_ask_for(monkeypatch):
    waits = []
    monkeypatch.setattr(net, "sleep", waits.append)
    answers = [
        httpx.Response(429, headers={"Retry-After": "7"}),
        httpx.Response(503),
        httpx.Response(200, json=[1]),
    ]
    net.TRANSPORT = httpx.MockTransport(lambda request: answers.pop(0))
    with net.client() as http:
        assert net.get_json(http, "https://query.wikidata.org/sparql") == [1]
    assert waits == [7.0, 10.0]


def test_a_server_that_stays_busy_gives_up(monkeypatch):
    monkeypatch.setattr(net, "sleep", lambda s: None)
    net.TRANSPORT = httpx.MockTransport(lambda request: httpx.Response(502))
    with net.client() as http, pytest.raises(net.SourceError, match=r"answered 502 \(tried 4 times\)"):
        net.get(http, "https://query.wikidata.org/sparql")


def test_not_found_is_not_retried():
    calls = []
    net.TRANSPORT = httpx.MockTransport(lambda request: calls.append(1) or httpx.Response(404))
    with net.client() as http, pytest.raises(net.SourceError, match="answered 404"):
        net.get(http, "https://commons.wikimedia.org/w/api.php")
    assert len(calls) == 1


def test_network_errors_are_retried_then_reported():
    def handler(request):
        raise httpx.ConnectError("down")

    net.TRANSPORT = httpx.MockTransport(handler)
    with net.client() as http, pytest.raises(net.SourceError, match="couldn't be reached"):
        net.get(http, "https://en.wikipedia.org/w/api.php")


def test_garbage_instead_of_json():
    net.TRANSPORT = httpx.MockTransport(lambda request: httpx.Response(200, text="<html>"))
    with net.client() as http, pytest.raises(net.SourceError, match="isn't JSON"):
        net.get_json(http, "https://en.wikipedia.org/w/api.php")


def test_find_consoles_by_their_wikipedia_article(wiki):
    with net.client() as http:
        found = wikidata.find_by_wikipedia(http, ["Game Boy", "Not A Console", "Game Boy"])
    assert found == {"Game Boy": "Q186437"}


def test_console_facts(wiki):
    with net.client() as http:
        facts = wikidata.console_facts(http, ["Q172742", "Q186437"])
    nes = facts["Q172742"]
    assert nes.released == "1983-07-15"
    assert (nes.released_jp, nes.released_na, nes.released_eu) == ("1983-07-15", "1985-10-18", "1986-09")
    assert nes.discontinued == "2003-09-25"
    assert nes.units_sold == 61_910_000  # the biggest figure given
    assert nes.makers == ["Q8093"]
    assert nes.followed_by == "Q183259" and nes.follows is None
    assert nes.image == "NES-Console-Set.jpg"
    assert nes.wikipedia_title == "Nintendo Entertainment System"
    gb = facts["Q186437"]
    assert gb.released == "1989" and gb.released_na is None and gb.image is None


def test_company_facts(wiki):
    with net.client() as http:
        facts = wikidata.company_facts(http, ["Q8093", "Q1132", "Q999999"])
    assert set(facts) == {"Q8093", "Q1132"}
    assert facts["Q8093"].founded == "1889-09-23" and facts["Q8093"].logo == "Nintendo.svg"
    assert facts["Q1132"].founded == "1986" and facts["Q1132"].wikipedia_title is None


def test_game_series(wiki):
    with net.client() as http:
        series = wikidata.game_series(http)
    ff = series["Q12396"]
    assert ff.started == "1987-12-18"
    assert ff.developers == ["Q1132", "Q999999"] and ff.publishers == []
    assert series["Q12395"].started == "1985"


def test_commons_file_info(wiki):
    with net.client() as http:
        infos = commons.file_info(http, ["NES-Console-Set.jpg", "Nintendo.svg", "Gone.jpg", ""])
    assert set(infos) == {"NES-Console-Set.jpg", "Nintendo.svg"}
    nes = infos["NES-Console-Set.jpg"]
    assert nes.thumb_url.endswith("nes-800.jpg")
    assert nes.artist == "Evan-Amos" and nes.license == "Public domain"
    assert nes.page_url == "https://commons.wikimedia.org/wiki/File:NES-Console-Set.jpg"
    assert infos["Nintendo.svg"].artist == "Nintendo & friends"


def test_wikipedia_intros_follow_redirects(wiki):
    with net.client() as http:
        texts = wikipedia.intros(http, ["Sega Genesis", "Game Boy", "Nothing Here"])
    assert texts == {
        "Sega Genesis": "The Sega Genesis is a 16-bit home console.",
        "Game Boy": "The Game Boy is a handheld game console.",
    }


def test_wikipedia_intros_shared_article_and_section_redirects(wiki):
    """Found in the first live run: when two asked titles land on one article,
    both get it (not only the last), and a redirect into a section of another
    article gets nothing, because that intro is about the other article."""
    with net.client() as http:
        texts = wikipedia.intros(
            http,
            ["Sega Genesis", "Mega Drive", "Sega Genesis (console)", "Game Boy", "Game Boy Camera"],
        )
    genesis = "The Sega Genesis is a 16-bit home console."
    assert texts == {
        "Sega Genesis": genesis,
        "Mega Drive": genesis,
        "Sega Genesis (console)": genesis,
        "Game Boy": "The Game Boy is a handheld game console.",
    }
