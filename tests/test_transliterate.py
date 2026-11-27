import unittest

from core.transliterate import detect_script, romanize_text


class TransliterationTests(unittest.TestCase):
    def test_detect_script(self):
        self.assertEqual(detect_script("Hello world"), "latin")
        self.assertEqual(detect_script("മലയാളം പാട്ട്"), "malayalam")
        self.assertEqual(detect_script("तुझ में रब दिखता है"), "hindi")
        self.assertEqual(detect_script("മലയാളം + हिंदी"), "mixed")

    def test_malayalam_to_manglish(self):
        self.assertEqual(romanize_text("മലയാളം പാട്ട്"), "malayaalam paattu")
        kudukku = romanize_text("കുടുക്ക് പൊട്ടിയ കുപ്പായം")
        self.assertIn("kudukku", kudukku)
        self.assertIn("pottiya", kudukku)
        self.assertIn("kuppaayam", kudukku)

        nadukku = romanize_text("നടുക്കിരുന്നവളാണേ നീ")
        self.assertIn("nadukkirunnavalaane", nadukku)
        self.assertIn("nee", nadukku)

    def test_hindi_to_hinglish(self):
        self.assertEqual(romanize_text("दिल"), "dil")
        self.assertEqual(romanize_text("तुझ में रब दिखता है"), "tujh men rab dikhta hai")
        self.assertEqual(romanize_text("ज़िंदगी"), "zindagi")
        self.assertEqual(romanize_text("प्यार"), "pyaar")

    def test_preserves_latin_and_punctuation(self):
        self.assertEqual(romanize_text("Come in here, dear boy!"), "Come in here, dear boy!")
        self.assertEqual(romanize_text("दिल (Heart)!"), "dil (Heart)!")


if __name__ == "__main__":
    unittest.main()
