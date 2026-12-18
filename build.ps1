$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
python -m PyInstaller --clean --noconfirm --onedir --windowed --name PromptDesk --icon desk.ico --add-data 'desk.ico;.' --add-data 'theme.qss;.' --exclude-module PIL --exclude-module numpy --exclude-module tkinter --collect-all defusedxml desk.pyw
if ($LASTEXITCODE) {throw 'PyInstaller failed'}
ISCC.exe setup.iss
if ($LASTEXITCODE) {throw 'Inno Setup failed'}
python -B portable.py
if ($LASTEXITCODE) {throw 'Portable build failed'}
