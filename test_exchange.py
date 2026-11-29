import html
import json
import unittest
from unittest.mock import Mock, patch

import requests
import server


def bank_page(groups, calculator=None):
    payload = {"exchange": {"data": groups}}
    if calculator is not None:
        payload["calculator"] = {"calculatorData": calculator}
    return '<div data-component="VExchange" data-initial="' + html.escape(json.dumps(payload), quote=True) + '"></div>'


def version(date, rows):
    return {"date": date, "value": {"cash": rows}}


def row(currency, unit, buy, sell):
    return {"icon": currency, "title": unit, "purchase": {"value": buy}, "sell": {"value": sell}}


class ExchangeTests(unittest.TestCase):
    def test_converter_uses_bank_directional_rates_and_timestamp(self):
        calculator = {
            "currencies": [{"value": "BYN"}, {"value": "USD"}, {"value": "RUB"}],
            "lastUpdated": {"data": "01.01.2026", "time": "16:00"},
            "ratesItems": [{"code": "ALFACLICK", "rates": {
                "USD": {"BYN": {"value": "2.9900"}, "RUB": {"value": "81.4000"}},
                "BYN": {"USD": {"value": "0.3305785123966900"}},
                "RUB": {"BYN": {"value": "0.0348190000000000"}},
            }}],
        }
        result = server.parse_alfa_converter(bank_page([], calculator))
        self.assertEqual(result["currencies"], ["BYN", "USD", "RUB"])
        self.assertEqual(result["updated_at"], "01.01.2026 16:00")
        self.assertEqual(result["rates"]["USD"]["BYN"], "2.9900")
        self.assertEqual(result["rates"]["BYN"]["USD"], "0.3305785123966900")
        self.assertEqual(result["rates"]["RUB"]["BYN"], "0.0348190000000000")
        self.assertNotIn("USD", result["rates"]["RUB"])

    def test_converter_rejects_unavailable_or_invalid_rate(self):
        calculator = {"currencies": [{"value": "USD"}, {"value": "BYN"}],
                      "lastUpdated": {"data": "01.01.2026", "time": "16:00"},
                      "ratesItems": [{"code": "ALFACLICK", "rates": {"USD": {"BYN": {"value": "-1"}}}}]}
        with self.assertRaises(ValueError):
            server.parse_alfa_converter(bank_page([], calculator))
        calculator["ratesItems"][0]["code"] = "CARDS"
        with self.assertRaises(ValueError):
            server.parse_alfa_converter(bank_page([], calculator))

    def test_latest_bank_rates_preserve_units_sides_and_types(self):
        groups = [
            {"title": "Курсы цифрового банка", "initialItems": [{"currenciesData": [
                version("2026-01-01 09:00:00", [row("USD", "1", "2.90", "3.10")]),
                version("2026-01-01 16:00:00", [row("USD", "1", "2.9900", "3.0200"),
                                               row("RUB", "100", "3.4819", "3.6750"),
                                               row("CNY", "10", "4.4300", "4.5800"),
                                               row(None, "EUR/USD", "1.1", "1.2")]),
            ]}]},
            {"title": "А-курс", "initialItems": [{"currenciesData": [
                version("2026-01-01 13:00:00", [row("USD", "1", "3.0000", "3.0000")])
            ]}]},
        ]
        parsed = server.parse_alfa_exchange(bank_page(groups))
        self.assertEqual(len(parsed), 2)
        self.assertEqual(parsed[0]["updated_at"], "01.01.2026 16:00")
        self.assertEqual(parsed[0]["rates"][0], {"currency": "USD", "unit": 1, "buy": "2.9900", "sell": "3.0200"})
        self.assertEqual(parsed[0]["rates"][1]["unit"], 100)
        self.assertEqual(parsed[0]["rates"][2]["unit"], 10)
        self.assertEqual(parsed[1]["type"], "А-курс")

    def test_missing_or_invalid_bank_data_never_produces_rates(self):
        for content in ("not a bank page", bank_page([]), bank_page([
                {"title": "Digital", "initialItems": [{"currenciesData": [
                    version("2026-01-01 16:00:00", [row("USD", "1", "invalid", "3.02")])
                ]}]}
        ])):
            with self.assertRaises((ValueError, KeyError)):
                server.parse_alfa_exchange(content)

    def test_unavailable_source_reports_error(self):
        for response in (Mock(status_code=403), Mock(status_code=200, text="unexpected html")):
            with patch("server.requests.get", return_value=response):
                result = server.alfa_exchange()
            self.assertFalse(result["available"])
            self.assertNotIn("groups", result)
            self.assertIn("не удалось", result["error"].lower())
        with patch("server.requests.get", side_effect=requests.Timeout()):
            self.assertFalse(server.alfa_exchange()["available"])

    def test_fetches_only_official_bank_and_reports_fetch_time(self):
        groups = [{"title": "Digital", "initialItems": [{"currenciesData": [
            version("2026-01-01 16:00:00", [row("USD", "1", "2.99", "3.02")])
        ]}]}]
        with patch("server.requests.get", return_value=Mock(status_code=200, text=bank_page(groups))) as get:
            result = server.alfa_exchange()
        self.assertTrue(result["available"])
        self.assertTrue(result["checked_at"])
        get.assert_called_once_with("https://www.alfabank.by/exchange/digital/",
                                    timeout=(3, 10), allow_redirects=False)


if __name__ == "__main__":
    unittest.main()
