# Shared argument handling for the local-only VedAmrit supervisor wrappers.
# Compatible with Windows PowerShell 5.1. Never installs, migrates, or edits settings.
function Invoke-VedAmritLocal {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)]
        [ValidateSet('start', 'stop', 'status')]
        [string]$Action,
        [string]$RuntimePython,
        [string]$OcrRoot = 'C:\Users\Care\OneDrive\Desktop\vedocrfinal\vedocr',
        [string]$VoiceRoot,
        [string]$DeviceSerial = '6dea27cd',
        [string]$AdbPath,
        [ValidateSet('usb', 'wifi', 'emulator')]
        [string]$ConnectionMode = 'usb',
        [string]$LanAddress,
        [switch]$Json,
        [Parameter(Mandatory = $true)]
        [ref]$ExitCode
    )

    $ExitCode.Value = 1
    try {
        $projectRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
        if ([string]::IsNullOrWhiteSpace($VoiceRoot)) {
            $VoiceRoot = Join-Path (Split-Path -Parent $projectRoot) 'vedamrit-voice-assistant'
        }
        if ([string]::IsNullOrWhiteSpace($OcrRoot)) {
            throw 'OcrRoot must specify the configured OCR repository path.'
        }
        # Optional services may be disabled or removed. Python decides which
        # repositories are required for this action; stop/status remain usable.
        $resolvedOcrRoot = [System.IO.Path]::GetFullPath($OcrRoot)
        $resolvedVoiceRoot = [System.IO.Path]::GetFullPath($VoiceRoot)
        if ([string]::IsNullOrWhiteSpace($RuntimePython)) {
            $RuntimePython = Join-Path $projectRoot 'backend\.venv\Scripts\python.exe'
        }
        $entryPoint = Join-Path $projectRoot 'scripts\local_vedamrit.py'
        foreach ($file in @($RuntimePython, $entryPoint)) {
            if (-not (Test-Path -LiteralPath $file -PathType Leaf)) {
                throw "Required existing file was not found: $file"
            }
        }
        $resolvedPython = (Resolve-Path -LiteralPath $RuntimePython -ErrorAction Stop).ProviderPath
        if ([string]::IsNullOrWhiteSpace($DeviceSerial)) {
            throw 'DeviceSerial must identify the intended device.'
        }
        $cliArguments = @(
            '-B', $entryPoint, $Action,
            '--root', $projectRoot,
            '--ocr-root', $resolvedOcrRoot,
            '--voice-root', $resolvedVoiceRoot,
            '--serial', $DeviceSerial,
            '--connection-mode', $ConnectionMode
        )
        if (-not [string]::IsNullOrWhiteSpace($LanAddress)) {
            $cliArguments += @('--lan-address', $LanAddress)
        }
        if (-not [string]::IsNullOrWhiteSpace($AdbPath)) {
            # A removed SDK must not prevent stopping owned non-ADB services.
            $cliArguments += @('--adb', $AdbPath)
        }
        if ($Json) {
            $cliArguments += '--json'
        }

        # Array arguments preserve spaces and avoid constructing shell commands.
        # Python owns detachment and service lifecycle; this wrapper stays synchronous.
        & $resolvedPython @cliArguments
        $ExitCode.Value = $LASTEXITCODE
    }
    catch {
        [Console]::Error.WriteLine("VedAmrit $Action failed: " + $_.Exception.Message)
        $ExitCode.Value = 1
    }
}
