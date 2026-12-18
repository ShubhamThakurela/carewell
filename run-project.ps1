param(
    [ValidateSet("web", "android", "ios")]
    [string]$MobilePlatform = "web",

    [switch]$BackendOnly,
    [switch]$MobileOnly,
    [switch]$SkipInstall
)

$ErrorActionPreference = "Stop"
$ProjectRoot = if ($PSScriptRoot) {
    $PSScriptRoot
} else {
    [System.AppDomain]::CurrentDomain.BaseDirectory.TrimEnd('\')
}
$BackendDir = Join-Path $ProjectRoot "backend"
$FrontendDir = Join-Path $ProjectRoot "carewell"
$BackendPython = Join-Path $BackendDir ".venv\Scripts\python.exe"

function Escape-SingleQuotedString {
    param([string]$Value)
    return $Value.Replace("'", "''")
}

if (-not (Test-Path $BackendDir)) {
    throw "Backend directory not found: $BackendDir"
}
if (-not (Test-Path $FrontendDir)) {
    throw "Frontend directory not found: $FrontendDir"
}

if (-not $MobileOnly) {
    if (-not (Test-Path $BackendPython)) {
        Write-Host "Creating the backend virtual environment..." -ForegroundColor Cyan

        $PythonCommand = Get-Command py -ErrorAction SilentlyContinue
        if ($PythonCommand) {
            & py -3 -m venv (Join-Path $BackendDir ".venv")
        }
        else {
            & python -m venv (Join-Path $BackendDir ".venv")
        }

        if ($LASTEXITCODE -ne 0) {
            throw "Failed to create the backend virtual environment."
        }
    }

    if (-not $SkipInstall) {
        Write-Host "Installing backend dependencies..." -ForegroundColor Cyan
        & $BackendPython -m pip install -r (Join-Path $BackendDir "requirements.txt")
        if ($LASTEXITCODE -ne 0) {
            throw "Failed to install backend dependencies."
        }
    }
}

if (-not $BackendOnly) {
    if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
        throw "npm was not found. Install Node.js and npm, then run this script again."
    }

    if (-not $SkipInstall) {
        Write-Host "Installing frontend dependencies..." -ForegroundColor Cyan
        Push-Location $FrontendDir
        try {
            
            npm ci
            if ($LASTEXITCODE -ne 0) {
                throw "Failed to install frontend dependencies."
            }
        }
        finally {
            Pop-Location
        }
    }
}

if (-not $MobileOnly) {
    $BackendCommand = "`$env:APP_ENV = 'development'; `$env:PHARMACY_OTP_MODE = 'local'; & '$((Escape-SingleQuotedString $BackendPython))' -m uvicorn app.main:app --reload"
    Start-Process -FilePath "powershell.exe" -ArgumentList @(
        "-NoExit",
        "-ExecutionPolicy", "Bypass",
        "-Command",
        "Set-Location -LiteralPath '$((Escape-SingleQuotedString $BackendDir))'; $BackendCommand"
    )
    Write-Host "Backend: http://127.0.0.1:8000" -ForegroundColor Green
}

if (-not $BackendOnly) {
    $ApiBaseUrl = $env:EXPO_PUBLIC_API_URL
    if ($MobilePlatform -eq "web" -and (
        [string]::IsNullOrWhiteSpace($ApiBaseUrl) -or
        $ApiBaseUrl -match '^https?://0\.0\.0\.0(?::|/)'
    )) {
        $ApiBaseUrl = "http://127.0.0.1:8000"
    }
    if ($ApiBaseUrl -match '^https?://0\.0\.0\.0(?::|/)') {
        throw "EXPO_PUBLIC_API_URL cannot use 0.0.0.0 as a client address. Set it to a reachable backend URL."
    }

    $ApiBaseUrlCommand = if ([string]::IsNullOrWhiteSpace($ApiBaseUrl)) {
        ""
    } else {
        "`$env:EXPO_PUBLIC_API_URL = '$((Escape-SingleQuotedString $ApiBaseUrl))'; "
    }
        $MobileCommand = "${ApiBaseUrlCommand}& npm.cmd start -- --$MobilePlatform -c"
    Start-Process -FilePath "powershell.exe" -ArgumentList @(
        "-NoExit",
        "-ExecutionPolicy", "Bypass",
        "-Command",
        "Set-Location -LiteralPath '$((Escape-SingleQuotedString $FrontendDir))'; $MobileCommand"
    )
    Write-Host "Frontend Expo platform: $MobilePlatform" -ForegroundColor Green
}
