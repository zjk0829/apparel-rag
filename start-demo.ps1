$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$env:APP_MODE = 'demo'
$env:DATABASE_URL = 'sqlite:///runtime/ecommerce.db'
$env:PYTHONUTF8 = '1'
if (-not (Test-Path -LiteralPath '.venv/Scripts/python.exe')) {
    python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw '创建虚拟环境失败' }
    & ./.venv/Scripts/python.exe -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw '安装失败，请检查网络后手动 pip install -r requirements.txt' }
}
& ./.venv/Scripts/python.exe -m uvicorn app:app --host 127.0.0.1 --port 18080
