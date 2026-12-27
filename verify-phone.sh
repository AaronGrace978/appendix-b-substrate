#!/usr/bin/env bash
set -eu
curl -fsSL https://github.com/AaronGrace978/appendix-b-substrate/releases/download/v1.0.1/Appendix-B-v1.0.1-android.apk -o previous.apk
echo '24da202c045a345076a2f4137be18bfa9a20f74f4541ae50861fbdb750c9ed24  previous.apk' | sha256sum -c -
adb install previous.apk
adb install -r "dist/$APK"
adb shell dumpsys package io.bostonai.appendix | grep -F "versionName=1.0.3"
adb shell am start -W io.bostonai.appendix/.LabActivity
sleep 7
adb exec-out screencap -p > phone-start.png
adb shell uiautomator dump /sdcard/start.xml
adb pull /sdcard/start.xml
grep -q 'Try a local check' start.xml
python - <<'PY'
import xml.etree.ElementTree as ET
import subprocess, re, time
for name in ('Try a local check', 'Check &amp; save'.replace('&amp;', '&')):
    node = next(n for n in ET.parse('start.xml').iter('node') if n.get('text','').startswith(name))
    l,t,r,b = map(int,re.findall(r'\d+',node.get('bounds')))
    subprocess.run(['adb','shell','input','tap',str((l+r)//2),str((t+b)//2)], check=True)
    time.sleep(2)
    subprocess.run(['adb','shell','uiautomator','dump','/sdcard/start.xml'], check=True)
    subprocess.run(['adb','pull','/sdcard/start.xml'], check=True)
PY
adb exec-out screencap -p > phone-evidence.png
grep -q 'REFUTED' start.xml
grep -q 'INDEPENDENTLY VERIFIED' start.xml
