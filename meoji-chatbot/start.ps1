$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not (Test-Path -LiteralPath 'dist/index.html')) {
    npm run build
    if ($LASTEXITCODE -ne 0) { throw '프런트엔드 빌드에 실패했습니다.' }
}
Write-Host '머지 로컬 서비스: http://127.0.0.1:5001'
Write-Host '실제 행사 데이터를 등록하거나 팀 백엔드에 통합해야 추천할 행사가 표시됩니다.'
python server/run.py
