# sign-pdf

Offline CLI that stamps your signature on a PDF. It OCRs the pages (tesseract), finds
"signature" / "signé" / "sign" / "approuvé", and places your signature just below it,
never over other text. No upload, nothing leaves your machine.

## Install
```
sudo apt install tesseract-ocr tesseract-ocr-fra poppler-utils
pip install --user pypdf reportlab
install -m755 sign ~/.local/bin/sign
mkdir -p ~/.config/sign && cp my-signature.png ~/.config/sign/signature.png   # transparent PNG
```

## Use
```
sign contract.pdf              # OCR all pages, sign under the last match -> contract-signed.pdf
sign contract.pdf 3            # only page 3
sign contract.pdf --pick 2     # use match #2 from the printed list
```

## How it places the signature
1. OCRs each page and lists the matches (`1. page 2: 'Date et signature du client :'`).
2. Starts just below the chosen match (the last one unless `--pick N`).
3. Never covers text: every word OCR reads is an obstacle (3pt clearance). If the spot is taken it slides
   to the nearest free one (moving up costs 3x more than down), then tries 120pt and 90pt wide
   instead of 150pt. If nothing fits it exits with an error and writes no file.
4. Lines made of `____` or `....` are not obstacles, so you can sign on a signature line.
5. No match: bottom-right of the last page (or the given page), same free-space rule.

Rotated (`/Rotate`) and cropped pages are handled; the rotation is baked into the page first.

## Configuration
- Signature image: `~/.config/sign/signature.png` (transparent PNG), or set `SIGN_SIGNATURE=/path/to.png`.

## Limits
- Avoids text OCR can read; not logos, stamps, table borders or drawn boxes. Faint or tiny print OCR misses can still be covered.
- Baking the rotation re-renders rotated scans slightly differently (text edges shift by a pixel or two).
- The stamp is an image, not a cryptographic signature.
- Always check the output before sending it.

## Tests
Every `examples/X.pdf` (unsigned) is paired with `examples/X-signed.pdf` (a known-good result).
For each pair the tests run `sign` on a temporary copy and require that:
- the new signature's center is within 50pt of the reference signature's center, on the same page;
- its ink covers at most 0.2% of dark pixels of the original (it does not overwrite text).

The tests sign with a synthetic red signature (via `SIGN_SIGNATURE`), so they don't need your real one.
Add a case by dropping a new `X.pdf` + `X-signed.pdf` pair in `examples/`.
```
python3 -m unittest discover -s tests -v     # needs pdftoppm, tesseract, pypdf, reportlab, Pillow
```
Thresholds (`MAX_CENTER_DIST_PT`, `MAX_OVERLAP`) are at the top of `tests/test_examples.py`.
