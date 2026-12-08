[CmdletBinding()]
param(
    [string]$RuntimePython,
    [string]$OcrRoot = 'C:\Users\Care\OneDrive\Desktop\vedocrfinal\vedocr',
    [string]$VoiceRoot,
    [string]$DeviceSerial = '6dea27cd',
    [string]$AdbPath,
    [ValidateSet('usb', 'wifi', 'emulator')]
    [string]$ConnectionMode = 'usb',
    [string]$LanAddress,
    [switch]$Json
)

. (Join-Path $PSScriptRoot 'VedAmrit.Local.ps1')
$localExitCode = 1
Invoke-VedAmritLocal -Action status -RuntimePython $RuntimePython -OcrRoot $OcrRoot `
    -VoiceRoot $VoiceRoot -DeviceSerial $DeviceSerial -AdbPath $AdbPath -Json:$Json `
    -ConnectionMode $ConnectionMode -LanAddress $LanAddress `
    -ExitCode ([ref]$localExitCode)
exit $localExitCode
