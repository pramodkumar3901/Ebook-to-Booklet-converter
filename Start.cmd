@echo off
rem Double-click to start, or drag a book onto this file.
python -c "import pymupdf, tkinter" 2>nul || (
  echo This app needs Python and PyMuPDF. Install Python, then run:
  echo   python -m pip install pymupdf
  pause
  exit /b 1
)
start "" pythonw "%~dp0app.py" "%~1"
