"""Regression pipeline: run `sign` on every examples/<name>.pdf and compare with examples/<name>-signed.pdf.

Rules checked per pair:
  1. the new signature's center is within MAX_CENTER_DIST_PT of the reference signature's center (same page);
  2. the new signature's ink lies on (almost) no dark pixel of the original, i.e. it does not overwrite text.

How signatures are located (independent of sign's own OCR):
  - new output: tests sign with a pure-red synthetic signature, so its pixels are the red ones in the render;
  - reference: pixels that differ from the original. Rotated scans get re-rendered when sign bakes the
    rotation in, so the diff is taken against whichever of {plain, rotation-baked} original is closest.

Add a case: drop X.pdf (unsigned) and X-signed.pdf (a correct result) into examples/.
Run:  python3 -m unittest discover -s tests -v
"""
import os, subprocess, sys, tempfile, unittest
from pathlib import Path
from PIL import Image, ImageChops, ImageDraw
from pypdf import PdfReader, PdfWriter

ROOT = Path(__file__).resolve().parent.parent
SIGN = ROOT / "sign"
EXAMPLES = ROOT / "examples"

DPI = 100
MAX_CENTER_DIST_PT = 50  # how far the new signature may sit from the reference one
MAX_OVERLAP = 0.002      # share of signature ink allowed over dark pixels of the original
DIFF_LEVEL, MIN_PIXELS, DARK = 24, 30, 160  # gray diff counted as "changed" / noise floor / "text" gray level


def render(pdf, outdir):
    subprocess.run(["pdftoppm", "-r", str(DPI), "-png", str(pdf), str(Path(outdir) / "p")], check=True)
    return [Image.open(f).convert("RGB") for f in sorted(Path(outdir).glob("p-*.png"))]


def bake_rotation(src, dst):
    w = PdfWriter(clone_from=PdfReader(src))
    for p in w.pages:
        p.transfer_rotation_to_content()
    w.write(dst)


def count(mask):
    return mask.histogram()[255]


def reference_ink(bases, signed_pages):
    """{page_index: mask} of pixels changed in the signed file, against the closest base render."""
    best = None
    for base in bases:
        assert len(base) == len(signed_pages), "page count differs"
        out = {}
        for i, (o, s) in enumerate(zip(base, signed_pages)):
            assert o.size == s.size, f"page {i + 1}: rendered size differs {o.size} vs {s.size}"
            m = ImageChops.difference(o.convert("L"), s.convert("L")).point(lambda v: 255 if v > DIFF_LEVEL else 0)
            if count(m) >= MIN_PIXELS:
                out[i] = m
        total = sum(count(m) for m in out.values())
        if best is None or total < best[0]:
            best = (total, out)
    return best[1]


def red(im):
    r, g, b = im.split()
    hi, lo = (lambda v: 255 if v > 150 else 0), (lambda v: 255 if v < 110 else 0)
    return ImageChops.multiply(ImageChops.multiply(r.point(hi), g.point(lo)), b.point(lo))


def new_ink(base_pages, new_pages):
    """{page_index: mask} of red pixels that the original did not already have."""
    assert len(base_pages) == len(new_pages), "page count differs"
    out = {}
    for i, (o, n) in enumerate(zip(base_pages, new_pages)):
        m = ImageChops.subtract(red(n), red(o))
        if count(m) >= MIN_PIXELS:
            out[i] = m
    return out


def center_pt(mask):
    l, t, r, b = mask.getbbox()
    return (l + r) / 2 * 72 / DPI, (t + b) / 2 * 72 / DPI


def pairs():
    return [(s.with_name(s.name[: -len("-signed.pdf")] + ".pdf"), s) for s in sorted(EXAMPLES.glob("*-signed.pdf"))]


class Examples(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        # synthetic red signature whose ink fills its whole rectangle: tests never need the real one
        sig = Image.new("RGBA", (306, 109), (0, 0, 0, 0))
        d = ImageDraw.Draw(sig)
        d.rectangle([0, 0, 305, 108], outline=(255, 0, 0, 255), width=5)
        d.line([0, 108, 305, 0], fill=(255, 0, 0, 255), width=5)
        cls.sig = Path(cls.tmp.name) / "signature.png"
        sig.save(cls.sig)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_examples_exist(self):
        self.assertTrue(pairs(), f"no *-signed.pdf in {EXAMPLES}")
        for orig, signed in pairs():
            self.assertTrue(orig.is_file(), f"{signed.name} has no unsigned original {orig.name}")

    def test_every_example(self):
        for orig, signed in pairs():
            with self.subTest(example=orig.name):
                self.check(orig, signed)

    def check(self, orig, signed):
        work = Path(tempfile.mkdtemp(dir=self.tmp.name))
        for d in ("plain", "baked", "ref", "new"):
            (work / d).mkdir()
        copy = work / orig.name  # sign writes next to its input: never run it inside examples/
        copy.write_bytes(orig.read_bytes())
        run = subprocess.run([sys.executable, str(SIGN), str(copy)], capture_output=True, text=True,
                             env={**os.environ, "SIGN_SIGNATURE": str(self.sig)})
        self.assertEqual(run.returncode, 0, f"sign failed:\n{run.stdout}{run.stderr}")

        plain = render(orig, work / "plain")
        bake_rotation(orig, work / "baked.pdf")
        baked = render(work / "baked.pdf", work / "baked")
        ref = reference_ink([plain, baked], render(signed, work / "ref"))
        new = new_ink(plain, render(copy.with_name(orig.stem + "-signed.pdf"), work / "new"))

        self.assertEqual(len(ref), 1, f"reference {signed.name} should differ from the original on exactly one page, got {sorted(ref)}")
        self.assertEqual(sorted(new), sorted(ref), f"new signature is on page(s) {[p + 1 for p in new]}, reference on {[p + 1 for p in ref]}\n{run.stdout}")

        (page,) = ref
        (rx, ry), (nx, ny) = center_pt(ref[page]), center_pt(new[page])
        dist = ((rx - nx) ** 2 + (ry - ny) ** 2) ** 0.5
        self.assertLessEqual(dist, MAX_CENTER_DIST_PT,
                             f"signature center is {dist:.0f}pt from the reference (max {MAX_CENTER_DIST_PT}): "
                             f"reference ({rx:.0f},{ry:.0f}) new ({nx:.0f},{ny:.0f}) pt from top-left\n{run.stdout}")

        # dark in both renders = real text, not resampling noise on its edge
        dark = lambda im: im.convert("L").point(lambda v: 255 if v < DARK else 0)
        text = ImageChops.multiply(dark(plain[page]), dark(baked[page]))
        over = count(ImageChops.multiply(new[page], text))
        ink = count(new[page])
        self.assertLessEqual(over / ink, MAX_OVERLAP,
                             f"signature covers original text: {over}/{ink} ink pixels ({over / ink:.1%}, max {MAX_OVERLAP:.0%})\n{run.stdout}")


if __name__ == "__main__":
    unittest.main()
