# Offline PDF Compressor

A small desktop app for compressing PDF files locally. It uses PyMuPDF and does
not upload or send your documents anywhere.

## Run it

1. Install Python 3.10 or later.
2. Open a terminal in this folder and install the dependency:

   ```powershell
   python -m pip install -r requirements.txt
   ```

3. Start the app:

   ```powershell
   python app.py
   ```

Choose a PDF, select a compression level, and choose where to save the compressed
copy. The original file is not overwritten by default.

## Compression levels

- **Light**: favors image quality and makes smaller changes.
- **Balanced**: a middle ground for most PDFs.
- **Strong**: reduces high-resolution images more aggressively.

The app also optimizes PDF structure. PDFs made mostly of text or vector
graphics may not get smaller, and strong image compression can reduce image
detail. Saving a modified PDF can invalidate its digital signatures. Password-
protected PDFs must be unlocked before compression.
