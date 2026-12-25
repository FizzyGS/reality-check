# Builds the Android app. Result: android\app\build\outputs\apk\debug\app-debug.apk
$r = $PSScriptRoot
$env:JAVA_HOME = (Get-ChildItem "$r\tools\jdk" -Directory | Select-Object -First 1).FullName
$env:ANDROID_HOME = "$r\tools\sdk"
$env:GRADLE_USER_HOME = "$r\tools\gradle-home"
Push-Location "$r\android"
& "$r\tools\gradle-8.14.9\bin\gradle.bat" assembleDebug --console=plain @args
$code = $LASTEXITCODE
Pop-Location
exit $code
