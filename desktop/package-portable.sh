#!/usr/bin/env bash
# Package only the public desktop runtime. Python 3.10+ is supplied by the user.
set -euo pipefail
platform=$1
arch=$2
version=$(node -p "require('./desktop/package.json').version")
electron=$(node -p "require('./desktop/package.json').devDependencies.electron")
stage=$(mktemp -d)
mkdir -p "$stage/app/desktop" "$stage/app/appendix_b" dist
cp desktop/{main.cjs,preload.cjs,index.html,renderer.js,README.md,icon.png,icon.ico} "$stage/app/desktop/"
cp {runtime_v2,behavioral,desktop_bridge,chat_checks,code_runner,research,campaign,engines}.py LICENSE README.md CAMPAIGNS.md "$stage/app/"
cp appendix_b/*.py "$stage/app/appendix_b/"
node -e "const {name,productName,version,author,license}=require('./desktop/package.json');
  console.log(JSON.stringify({name,productName,version,author,license,main:'desktop/main.cjs'}))" > "$stage/app/package.json"
npm exec --yes --package=@electron/packager@20.3.1 -- electron-packager "$stage/app" "Appendix B" \
  --platform="$platform" --arch="$arch" --electron-version="$electron" --out="$stage/out" \
  --app-bundle-id=io.bostonai.appendix --app-version="$version" --no-prune --no-asar
app="$stage/out/Appendix B-$platform-$arch"
case "$platform" in
  linux)
    xvfb-run -a "$app/Appendix B" --smoke-test
    tar -czf "dist/Appendix-B-v$version-linux-$arch.tar.gz" -C "$stage/out" "Appendix B-$platform-$arch"
    ;;
  darwin)
    bundle="$app/Appendix B.app"
    codesign --force --deep --sign - "$bundle"
    codesign --verify --deep --strict "$bundle"
    "$bundle/Contents/MacOS/Appendix B" --smoke-test
    ditto -c -k --keepParent "$bundle" "dist/Appendix-B-v$version-macos-$arch.zip"
    ;;
  *) exit 1 ;;
esac
