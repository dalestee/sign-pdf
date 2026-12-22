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

No match: bottom-right of the last page. No free space: refuses and writes nothing.

## Limits
- Avoids text OCR can read; not logos, stamps or drawn boxes.
- The stamp is an image, not a cryptographic signature.
