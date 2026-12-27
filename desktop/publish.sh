#!/usr/bin/env bash
# Only when a version for others is wanted; build.sh is for every other update. Makes the narro.app that is given to others: all it runs on inside, signed with the Developer ID of this Mac's keychain, checked by Apple, in a disk image that is signed and checked as well.
# Usage: publish.sh PROFILE, the name under which `xcrun notarytool store-credentials` kept the account; without it nothing goes to Apple, and other Macs refuse the app.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
profile="${1:-}"
who="$(security find-identity -v -p codesigning | awk '/Developer ID Application/ { print $2; exit }')"
[ -n "$who" ] || { echo "There is no Developer ID Application certificate in the keychain."; exit 1; }
# Asked first, as the build takes minutes and the keychain keeps this login shut while the screen is locked.
[ -z "$profile" ] || xcrun notarytool history --keychain-profile "$profile" > /dev/null || { echo "Apple's login $profile did not open. Unlock the Mac, or store it with xcrun notarytool store-credentials."; exit 1; }
"$here/build.sh"
out="$here/published"
rm -rf "$out"
mkdir -p "$out/disk"
app="$out/disk/narro.app"
ditto "$here/src-tauri/target/release/bundle/macos/narro.app" "$app"
"$here/bundle.sh" "$app/Contents/Resources/narro"
xattr -cr "$app"

sign() { codesign --force --options runtime --timestamp --sign "$who" "$@"; }
while IFS= read -r file; do
  case "$file" in
    */narro/node/bin/node) sign --entitlements "$here/node.entitlements" "$file" ;;
    *) sign "$file" ;;
  esac
done < <(find "$app/Contents/Resources/narro" -type f \( -perm +111 -o -name '*.so' -o -name '*.dylib' -o -name '*.node' \) -exec file {} + | awk -F': *' '/Mach-O/ && !/for architecture/ { print $1 }')
sign "$app/Contents/Resources/narro recorder.app"
sign "$app"
codesign --verify --deep --strict "$app"

checked() {
  xcrun notarytool submit "$1" --keychain-profile "$profile" --wait | tee "$out/apple.txt"
  grep -q "status: Accepted" "$out/apple.txt"
}
if [ -n "$profile" ]; then
  ditto -c -k --keepParent "$app" "$out/narro.zip"
  checked "$out/narro.zip"
  rm "$out/narro.zip"
  xcrun stapler staple "$app"
fi
ln -s /Applications "$out/disk/Applications"
image="$out/narro_$(defaults read "$app/Contents/Info" CFBundleShortVersionString)_$(uname -m).dmg"
hdiutil create -quiet -volname narro -srcfolder "$out/disk" -format UDZO "$image"
codesign --timestamp --sign "$who" "$image"
if [ -n "$profile" ]; then
  checked "$image"
  xcrun stapler staple "$image"
  spctl --assess --type execute --verbose=2 "$app"
  spctl --assess --type open --context context:primary-signature --verbose=2 "$image"
fi
shasum -a 256 "$image"
