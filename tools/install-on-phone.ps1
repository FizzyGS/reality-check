# Connects a real Android phone (cable or Wi-Fi), installs the app and says exactly why if the phone refuses.
$root = Split-Path $PSScriptRoot
$adb = "$PSScriptRoot\sdk\platform-tools\adb.exe"
$apk = "$root\Reality Check.apk"
$log = "$root\install-on-phone.log"
$Host.UI.RawUI.WindowTitle = "Reality Check - connect the phone"
function Find-Phone {
    foreach ($line in (& $adb devices)) {
        if ($line -match '^(\S+)\s+device\s*$' -and $Matches[1] -notlike 'emulator-*') { return $Matches[1] }
    }
}
function Write-Both($text) { Write-Host $text; Add-Content -Path $log -Value $text -Encoding utf8 }
Set-Content -Path $log -Value "started $(Get-Date -Format 'HH:mm:ss')" -Encoding utf8

$phone = Find-Phone
if (-not $phone) {
    Write-Host "`n On the phone: Settings > System & updates > Developer options > Wireless debugging: ON"
    Write-Host " Tap the words 'Wireless debugging', then 'Pair device with pairing code'.`n"
    while (-not $phone) {
        $address = (Read-Host " 1. Address in the pop-up, like 192.168.1.231:37123").Trim()
        $code = (Read-Host " 2. The 6-digit code in the pop-up").Trim()
        $answer = (& $adb pair $address $code) -join ' '
        Write-Both " $answer"
        if ($answer -notmatch 'Successfully paired') { Write-Host " Not paired. Open the pop-up again, it shows new numbers.`n"; continue }
        Start-Sleep 3
        $phone = Find-Phone
        while (-not $phone) {
            $address = (Read-Host " 3. The pop-up is closed now. Address on the Wireless debugging page (other number at the end)").Trim()
            Write-Both " $((& $adb connect $address) -join ' ')"
            Start-Sleep 2
            $phone = Find-Phone
        }
    }
}
Write-Both " Phone connected: $phone"
foreach ($p in 'ro.product.model', 'ro.build.version.release', 'ro.product.cpu.abilist') { Write-Both " $p = $(& $adb -s $phone shell getprop $p)" }
Write-Both " storage: $((& $adb -s $phone shell df -h /data | Select-Object -Last 1))"
Write-Host "`n Installing, about a minute. If the phone asks, tap Install or Allow."
$answer = (cmd /c "`"$adb`" -s $phone install -r `"$apk`" 2>&1") -join ' '
Write-Both " $answer"
if ($answer -match 'Success') {
    & $adb -s $phone reverse tcp:8756 tcp:8756 | Out-Null
    & $adb -s $phone shell monkey -p com.realitycheck.app -c android.intent.category.LAUNCHER 1 | Out-Null
    Write-Both " INSTALLED"
    Write-Host "`n Done. Reality Check is open on the phone. Turn on the radar there."
} else { Write-Both " REFUSED"; Write-Host "`n The phone refused. Claude can read the reason, just say so in the chat." }
Read-Host "`n Press Enter to close"
