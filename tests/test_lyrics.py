import unittest

from server.lyrics import parse_lrc, plain_lines


class LRCParsingTests(unittest.TestCase):
    def test_timestamps_fractions_and_repeated_times(self):
        parsed = parse_lrc(
            "[ar:Artist]\n"
            "[00:01.25]First line\n"
            "[01:02][00:03.5]Repeated line\n"
            "[99:59.999]Last line\n"
            "not a lyric timestamp\n"
        )
        self.assertEqual(
            parsed,
            [
                {"time": 1.25, "text": "First line"},
                {"time": 3.5, "text": "Repeated line"},
                {"time": 62.0, "text": "Repeated line"},
                {"time": 5999.999, "text": "Last line"},
            ],
        )

    def test_empty_timestamped_lyric_is_retained(self):
        self.assertEqual(parse_lrc("[00:04]\n"), [{"time": 4.0, "text": ""}])

    def test_plain_lyrics_drop_blank_lines(self):
        self.assertEqual(
            plain_lines("one\n\n two \n"),
            [{"time": None, "text": "one"}, {"time": None, "text": " two "}],
        )


if __name__ == "__main__":
    unittest.main()
