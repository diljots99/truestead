"""T049, T050, T053, T055, T084, T089, T129: the price adapters on stored sample files, the
allow-listed fetch, the loaders and the `load_prices` command."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from pathlib import Path

import pytest
from django.core.management import call_command

from pfm.investments.application import price_load, prices
from pfm.investments.infrastructure.models import BullionRate, PublishedPrice
from pfm.investments.infrastructure.price_sources import bullion, exchange, fetch, json_prices, nps
from tests.integration.investments.conftest import owner_role

SAMPLES = Path(__file__).parents[2] / "fixtures" / "anonymised" / "f06"
D = dt.date
dec = Decimal
pytestmark = pytest.mark.django_db
NOW = dt.datetime(2026, 11, 28, tzinfo=dt.UTC)


def sample(name: str) -> str:
    return (SAMPLES / name).read_text("utf-8")


def test_exchange_reads_equity_series_and_falls_back_to_bse():
    nse = list(exchange.parse(sample("nse_eod_sample.csv")))
    assert [(q.identifier, q.price) for q in nse] == [("SAMPLECO", dec("250.50"))]
    both = exchange.with_fallback(sample("nse_eod_sample.csv"), sample("bse_eod_sample.csv"))
    assert {(q.identifier_type, q.identifier) for q in both} == {
        ("nse_symbol", "SAMPLECO"),
        ("bse_code", "500001"),
    }


def test_nps_bullion_crypto_and_foreign_skip_what_is_not_a_price():
    assert [q.identifier for q in nps.parse(sample("nps_nav_sample.csv"))] == ["SM001"]
    metals = list(bullion.parse(sample("bullion_sample.csv")))
    assert [(m.metal, m.purity) for m in metals] == [
        ("gold", "24K"),
        ("gold", "22K"),
        ("silver", "999"),
    ]
    crypto = list(json_prices.parse_crypto(sample("crypto_sample.json")))
    assert [(q.identifier, q.price) for q in crypto] == [("BTC", dec("6500000.5"))]
    foreign = list(json_prices.parse_foreign(sample("foreign_sample.json")))
    assert foreign[0].currency == "USD"
    assert list(json_prices.parse("not json", identifier_type="ticker", source="x")) == []
    assert list(json_prices.parse('{"date": "x"}', identifier_type="ticker", source="x")) == []


def test_fetch_only_reaches_allowed_https_hosts_and_sends_nothing_about_the_household():
    seen: list[str] = []

    def transport(url: str) -> bytes:
        seen.append(url)
        return b"SYMBOL,SERIES,CLOSE,DATE\n"

    allowed = {"prices.example.org"}
    assert fetch.get("https://prices.example.org/eod.csv", allowed, transport).startswith("SYMBOL")
    assert seen == ["https://prices.example.org/eod.csv"]  # no query string, no identifiers
    for bad in (
        "http://prices.example.org/eod.csv",
        "https://evil.example.com/eod.csv",
        "https://prices.example.org/eod.csv?holding=123",
    ):
        with pytest.raises(fetch.HostNotAllowed):
            fetch.get(bad, allowed, transport)
    with pytest.raises(ValueError):
        fetch.get("https://prices.example.org/x", allowed, lambda url: b"x" * (fetch.MAX_BYTES + 1))


def test_loading_stores_prices_for_held_instruments_only(make_instrument, make_holding):
    held = make_instrument(identifier_type="nse_symbol", identifier="SAMPLECO", kind="stock")
    make_instrument(identifier_type="nse_symbol", identifier="OTHERCO", kind="stock")
    make_holding(kind="stock", instrument_id=held.id, display_name="Sample Co")
    quotes = list(exchange.parse(sample("nse_eod_sample.csv")))
    with owner_role():
        assert price_load.load_quotes(quotes, NOW) == 1
        assert price_load.load_quotes(quotes, NOW) == 0  # the same file again changes nothing
    assert PublishedPrice.objects.get(instrument=held).price == dec("250.50")


def test_load_bullion_supersedes_a_revised_rate():
    rates = list(bullion.parse(sample("bullion_sample.csv")))
    with owner_role():
        assert price_load.load_bullion(rates, NOW) == 3
        assert price_load.load_bullion(rates, NOW) == 0
        revised = [bullion.MetalQuote("gold", "24K", D(2026, 11, 27), dec("7900"))]
        assert price_load.load_bullion(revised, NOW) == 1
    got, newest = prices.bullion_rates("gold", D(2026, 11, 28))
    assert got["24K"] == dec("7900") and newest == D(2026, 11, 27)
    assert BullionRate.objects.filter(metal="gold", purity="24K").count() == 2


def test_the_load_prices_command_reads_each_source(make_instrument, make_holding, tmp_path):
    fund = make_instrument(identifier="123456")
    make_holding(instrument_id=fund.id)
    amfi_file = tmp_path / "amfi.txt"
    amfi_file.write_text("123456;-;-;Sample;10.5000;27-Nov-2026\n", "utf-8")
    call_command("load_prices", "amfi", str(amfi_file))
    assert PublishedPrice.objects.get(instrument=fund).price == dec("10.5000")
    for source, name in (
        ("exchange", "nse_eod_sample.csv"),
        ("nps", "nps_nav_sample.csv"),
        ("bullion", "bullion_sample.csv"),
        ("crypto", "crypto_sample.json"),
        ("foreign", "foreign_sample.json"),
    ):
        extra = ["--bse", str(SAMPLES / "bse_eod_sample.csv")] if source == "exchange" else []
        call_command("load_prices", source, str(SAMPLES / name), *extra)
    with pytest.raises(Exception, match="No such file"):
        call_command("load_prices", "amfi", str(tmp_path / "missing"))


def test_seed_investments_adds_a_sample_portfolio(household):
    from pfm.common.clock import get_clock
    from pfm.identity.application.membership import actor_for
    from pfm.investments.application import portfolio

    call_command("seed_investments", "--email", household["owner"].email)
    summary = portfolio.portfolio_summary(
        actor_for(household["owner"].pk), get_clock().now().date()
    )
    assert len(summary["holdings"]) == 2
    with pytest.raises(Exception, match="No household"):
        call_command("seed_investments", "--email", "nobody@example.test")


def test_refresh_tolerates_a_failing_source_and_stores_the_rest(make_instrument, make_holding):
    fund = make_instrument(identifier="123456")
    make_holding(instrument_id=fund.id)
    sources = price_load.parse_sources(
        "amfi=https://nav.example.org/a,nps=https://evil.example.net/n?x=1,junk,bullion=https://b.example.org/b"
    )
    assert set(sources) == {"amfi", "nps", "bullion"}

    def transport(url: str) -> bytes:
        if "nav.example" in url:
            return b"123456;-;-;Sample;12.5000;27-Nov-2026\n"
        if "b.example" in url:
            return sample("bullion_sample.csv").encode()
        raise OSError("down")

    with owner_role():
        stored = price_load.refresh(sources, NOW, transport)
    assert stored == {"amfi": 1, "nps": 0, "bullion": 3}
    for name, text in (
        ("nps", "nps_nav_sample.csv"),
        ("exchange", "nse_eod_sample.csv"),
        ("crypto", "crypto_sample.json"),
        ("foreign", "foreign_sample.json"),
    ):
        with owner_role():
            price_load.refresh(
                {name: "https://p.example.org/f"}, NOW, lambda url, t=text: sample(t).encode()
            )


def test_the_celery_job_does_nothing_without_configured_sources(settings):
    from pfm.investments.infrastructure import tasks

    settings.INVESTMENT_PRICE_URLS = ""
    assert tasks.fetch_prices() == {}
    settings.INVESTMENT_PRICE_URLS = "amfi=http://insecure.example.org/a"
    assert tasks.fetch_prices() == {"amfi": 0}
