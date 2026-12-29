$ErrorActionPreference="Stop"
Set-Location $PSScriptRoot
$env:JAVA_HOME="C:\Program Files\Android\Android Studio\jbr"
$env:PATH="$env:JAVA_HOME\bin;$env:PATH"
$sdk="$HOME\AppData\Local\Android\Sdk"
$b="$sdk\build-tools\35.0.0"
$jar="$sdk\platforms\android-36\android.jar"
New-Item -ItemType Directory -Force build,build/classes,build/dex | Out-Null
javac -encoding UTF-8 --release 11 -classpath $jar -d build/classes Main.java
if($LASTEXITCODE){throw "javac"}
jar cf build/classes.jar -C build/classes .
& "$b\d8.bat" --min-api 31 --lib $jar --output build/dex build/classes.jar
if($LASTEXITCODE){throw "dex"}
& "$b\aapt2.exe" compile res\drawable\attendvision.png -o build/res.zip
if($LASTEXITCODE){throw "resources"}
& "$b\aapt2.exe" link -I $jar build/res.zip --manifest AndroidManifest.xml -o build/app.apk
if($LASTEXITCODE){throw "manifest"}
jar uf build/app.apk -C build/dex classes.dex
& "$b\zipalign.exe" -f 4 build/app.apk build/aligned.apk
if(!(Test-Path ../private/nearby.p12)){
 $pw=[guid]::NewGuid().ToString("N")
 Set-Content ../private/nearby.pass $pw -Encoding ascii
 keytool -genkeypair -alias nearby -keystore ../private/nearby.p12 -storepass:file ../private/nearby.pass -keyalg RSA -validity 3650 -dname "CN=AttendVision Local Pilot"
}
& "$b\apksigner.bat" sign --ks ../private/nearby.p12 --ks-pass file:../private/nearby.pass --out AttendVision.apk build/aligned.apk
if($LASTEXITCODE){throw "sign"}
& "$b\apksigner.bat" verify --verbose AttendVision.apk
