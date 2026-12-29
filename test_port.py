import unittest
from port import img, parse, verify


class LayoutTests(unittest.TestCase):
    def test_unchanged(self):
        with self.assertRaisesRegex(ValueError, 'still stock'):
            verify(img)

    def test_platform(self):
        buf = bytearray(img)
        buf[4096] ^= 1
        with self.assertRaisesRegex(ValueError, 'platform changed'):
            verify(buf)

    def test_bounds(self):
        with self.assertRaisesRegex(ValueError, 'truncated table'):
            parse(img[:10000])

    def test_dtb(self):
        buf = bytearray(img)
        buf[4096 + ((119871834+4095)//4096)*4096] ^= 1
        with self.assertRaisesRegex(ValueError, 'DTB changed'):
            verify(buf)

    def test_oversize(self):
        with self.assertRaisesRegex(ValueError, 'image size'):
            parse(img + b'X')


if __name__ == '__main__':
    unittest.main()
