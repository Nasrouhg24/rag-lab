"""Print the offline deck using a local Chromium browser."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

root = Path(__file__).resolve().parent
browser = os.environ.get("CHROME_BIN") or next(
    (shutil.which(name) for name in ("chromium", "chromium-browser", "google-chrome")
     if shutil.which(name)), None)
if not browser:
    browser = next((Path.home()/".cache/ms-playwright").glob(
        "chromium_headless_shell-*/**/chrome-headless-shell"), None)
if not browser:
    raise SystemExit("Set CHROME_BIN to a local Chromium executable.")
with tempfile.TemporaryDirectory() as tmp:
    output = Path(tmp)/"deck.pdf"
    flags = ["--no-sandbox"] if os.geteuid() == 0 else []
    subprocess.run([browser, "--headless", *flags, "--disable-gpu",
                    "--user-data-dir="+tmp, "--no-pdf-header-footer",
                    "--print-to-pdf="+str(output), (root/"index.html").as_uri()], check=True)
    if subprocess.check_output(["qpdf", "--show-npages", output]).strip() != b"3":
        raise SystemExit("Expected three slides")
    shutil.copyfile(output, root/"RAG_Poisoning_Slides.pdf")
