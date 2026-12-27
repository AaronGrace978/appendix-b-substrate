#!/usr/bin/env bash
set -eu
adb install android/build/outputs/apk/debug/*-debug.apk
adb install android/build/outputs/apk/androidTest/debug/*-debug-androidTest.apk
adb shell am start -W io.bostonai.appendix/.LabActivity
sleep 5
adb exec-out screencap -p > phone.png
adb shell am force-stop io.bostonai.appendix
adb shell am instrument -w io.bostonai.appendix.test/io.bostonai.appendix.Smoke | tee smoke.txt
adb logcat -d -t 1500 > smoke-device.txt
grep -q APPENDIX_OK smoke.txt
