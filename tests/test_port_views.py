import io
from importlib.util import find_spec
from pathlib import Path
import tempfile
import unittest


@unittest.skipUnless(find_spec("PIL") and find_spec("numpy"),"PNG packaging needs Pillow and NumPy")
class ViewPrivacy(unittest.TestCase):
    def sample(self):
        from PIL import Image,PngImagePlugin
        image=Image.new("RGBA",(11,7),(19,100,233,215))
        meta=PngImagePlugin.PngInfo()
        meta.add_text("File","example-local-directory")
        meta.add_itxt("Scene","testing-unpublished-metadata")
        fp=io.BytesIO()
        image.save(fp,format="PNG",pnginfo=meta)
        return fp.getvalue()

    def test_strip_reject_and_compare(self):
        from tools.port_views import sanitized,public_png
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"view.png"
            data=self.sample()
            path.write_bytes(data)
            with self.assertRaises(ValueError):
                public_png(path)
            clean=sanitized(data)
            self.assertNotIn(b"unpublished",clean)
            self.assertNotIn(b"local-directory",clean)
            path.write_bytes(clean)
            self.assertEqual(public_png(path),clean)

    def test_malformed_png(self):
        from tools.port_views import sanitized
        data=self.sample()
        for bad in (data[:-2],data+b"other",data[:43]+b"\x7f"+data[44:],b"not an image"):
            with self.assertRaises(ValueError):
                sanitized(bad)
