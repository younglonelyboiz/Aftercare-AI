"""Install Ubuntu 22.04 OCR runtime inside the active venv, without sudo.

For other OS versions, prefer system tesseract + vie/eng language packages.
Uses configured apt repositories and verifies dependencies by running --list-langs.
"""
import os
import platform
from pathlib import Path
import subprocess
import sys
import tempfile


def main():
    if sys.prefix==sys.base_prefix:raise RuntimeError('Run this script with the project venv Python.')
    if platform.machine()!='x86_64':raise RuntimeError('Portable installer targets x86_64; install system Tesseract for this architecture.')
    release=Path('/etc/os-release').read_text()
    if 'VERSION_ID="22.04"' not in release or 'ID=ubuntu' not in release:
        raise RuntimeError('Portable installer targets Ubuntu 22.04. Install system tesseract-ocr and tesseract-ocr-vie instead.')
    root=Path(sys.prefix)/'ocr-runtime'
    root.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='aftercare-ocr-download-') as tmp:
        subprocess.run(['apt-get','download','tesseract-ocr','tesseract-ocr-vie','tesseract-ocr-eng','libtesseract4','liblept5'],cwd=tmp,check=True)
        for package in Path(tmp).glob('*.deb'):
            subprocess.run(['dpkg-deb','-x',str(package),str(root)],check=True)
    env=os.environ|{'LD_LIBRARY_PATH':str(root/'usr/lib/x86_64-linux-gnu'),
                    'TESSDATA_PREFIX':str(root/'usr/share/tesseract-ocr/4.00/tessdata')}
    result=subprocess.run([str(root/'usr/bin/tesseract'),'--list-langs'],env=env,check=True,capture_output=True,text=True)
    if not {'vie','eng'}.issubset(set(result.stdout.split())):raise RuntimeError('Missing OCR languages')
    print(result.stdout)
    print('Installed project-local OCR:',root)


if __name__=='__main__':main()
