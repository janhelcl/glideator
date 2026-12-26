import unittest

from ground_crew.queries import LOCAL, queries

COVERED = ["AT", "CH", "CZ", "DE", "ES", "FR", "HU", "IT", "PL", "PT", "RO", "SI", "SK"]


def assert_shape(case, result):
    case.assertEqual(len(result), 3)
    case.assertEqual(len(set(result)), 3)
    for query in result:
        case.assertIsInstance(query, str)
        case.assertTrue(query.strip())
        case.assertEqual(query, " ".join(query.split()))


class QueriesTests(unittest.TestCase):
    def test_shape_for_every_covered_country_and_fallback(self):
        for country in COVERED + ["US", "GB", "XX", ""]:
            with self.subTest(country=country):
                assert_shape(self, queries("Test Site", country))

    def test_deterministic(self):
        args = ("Jevinka", "CZ", ["Jevinka", "46.5, 7.9", "Brno"])
        self.assertEqual(queries(*args), queries(*args))

    def test_country_code_is_case_and_space_insensitive(self):
        self.assertEqual(queries("Križ", " cz "), queries("Križ", "CZ"))

    def test_english_fallback_worldwide(self):
        self.assertEqual(
            queries("Big Bear", "US"),
            [
                "Big Bear paragliding",
                "Big Bear paragliding club",
                "Big Bear paragliding takeoff rules",
            ],
        )

    def test_switzerland_covers_german_french_and_italian(self):
        result = queries("San Bernardino", "CH")
        self.assertIn("Gleitschirm", result[0])
        self.assertIn("parapente", result[1])
        self.assertIn("parapendio", result[2])

    def test_local_terms_are_used(self):
        samples = {
            "AT": ("Gleitschirm", "Gleitschirmverein", "Startplatz"),
            "CH": ("Gleitschirm", "club parapente", "parapendio"),
            "CZ": ("paragliding", "paragliding klub", "pravidla"),
            "DE": ("Gleitschirm", "Gleitschirmverein", "Startplatz"),
            "ES": ("parapente", "club parapente", "despegue"),
            "FR": ("parapente", "club parapente", "décollage"),
            "HU": ("siklóernyő", "siklóernyős klub", "szabályok"),
            "IT": ("parapendio", "club parapendio", "decollo"),
            "PL": ("paralotnictwo", "klub paralotniowy", "regulamin"),
            "PT": ("parapente", "clube parapente", "descolagem"),
            "RO": ("parapantă", "club parapantă", "decolare"),
            "SI": ("jadralno padalstvo", "klub jadralnih padalcev", "vzlet"),
            "SK": ("paragliding", "paragliding klub", "pravidlá"),
        }
        self.assertEqual(set(samples), set(LOCAL))
        for country, (term, club, rules) in samples.items():
            with self.subTest(country=country):
                result = queries("Test Site", country)
                self.assertIn(term, result[0])
                self.assertIn(club, result[1])
                self.assertIn(rules, result[2])

    def test_first_distinct_alias_drives_takeoff_query(self):
        result = queries("Schilparat", "CH", ["46.7, 8.2", "Schilparat", "Molteno"])
        self.assertIn("Molteno", result[2])
        self.assertNotIn("46.7", result[2])
        self.assertEqual(result[:2], queries("Schilparat", "CH")[:2])

    def test_coordinate_aliases_are_never_used(self):
        for alias in ["46.52, 7.58", "(46.5, 7.6)", "47.1 8.2"]:
            with self.subTest(alias=alias):
                result = queries("Site", "AT", [alias])
                assert_shape(self, result)
                self.assertNotIn("46", result[2])
                self.assertNotIn("47", result[2])

    def test_missing_aliases_fall_back_to_site_name(self):
        self.assertEqual(queries("Križ", "SK"), queries("Križ", "SK", []))
        self.assertEqual(queries("Križ", "SK"), queries("Križ", "SK", ["  ", "križ"]))

    def test_whitespace_is_normalized(self):
        self.assertEqual(
            queries("  La   Thuile  ", "FR", ["  La Thuile  ", "  Arouca  "]),
            [
                "La Thuile parapente",
                "La Thuile club parapente",
                "Arouca parapente décollage règlement",
            ],
        )

    def test_empty_name_is_rejected(self):
        with self.assertRaises(ValueError):
            queries("   ", "CZ")


if __name__ == "__main__":
    unittest.main()
