import random
import struct
import tempfile
import unittest
import zlib
from pathlib import Path

import pymupdf as fitz

from app import PROFILES, compress_pdf


class CompressPdfTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp_dir.name)
        self.source = self.directory / "source.pdf"
        with fitz.open() as document:
            page = document.new_page()
            page.insert_text((72, 72), "A local PDF compression test.")
            document.save(self.source)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_compresses_to_a_separate_valid_pdf(self) -> None:
        destination = self.directory / "compressed.pdf"

        result = compress_pdf(self.source, destination, PROFILES["Balanced (recommended)"])

        self.assertTrue(destination.is_file())
        self.assertEqual(result.input_size, self.source.stat().st_size)
        with fitz.open(destination) as document:
            self.assertEqual(document.page_count, 1)
            self.assertIn("A local PDF compression test.", document[0].get_text())

    def test_does_not_allow_overwriting_the_source(self) -> None:
        with self.assertRaisesRegex(ValueError, "original PDF stays untouched"):
            compress_pdf(self.source, self.source, PROFILES["Balanced (recommended)"])

    def test_reduces_a_high_resolution_embedded_image(self) -> None:
        image_source = self.directory / "image.pdf"
        image_output = self.directory / "image_compressed.pdf"
        width = height = 1000
        randomizer = random.Random(12)
        raw_pixels = b"".join(
            b"\x00" + randomizer.randbytes(width * 3) for _ in range(height)
        )

        def chunk(name: bytes, data: bytes) -> bytes:
            payload = name + data
            checksum = struct.pack(">I", zlib.crc32(payload))
            return struct.pack(">I", len(data)) + payload + checksum

        png_data = (
            b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw_pixels, level=1))
            + chunk(b"IEND", b"")
        )
        with fitz.open() as document:
            page = document.new_page()
            page.insert_image(fitz.Rect(72, 72, 372, 372), stream=png_data)
            document.save(image_source)

        result = compress_pdf(
            image_source,
            image_output,
            PROFILES["Balanced (recommended)"],
        )

        self.assertLess(result.output_size, result.input_size)
        with fitz.open(image_output) as document:
            self.assertEqual(document.page_count, 1)
            self.assertEqual(len(document[0].get_images()), 1)


if __name__ == "__main__":
    unittest.main()
