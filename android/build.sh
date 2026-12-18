#!/usr/bin/env bash
# Build the two Android apps with the plain SDK tools: no Gradle, no Android Studio.
#   build/cc0ac-weather.apk (+ .aab for Play): CC0AC Weather, org.cc0ac.weather (android/weather)
#   build/cc0ac-kiosk.apk: CC0AC Kiosk, org.cc0ac.weatherkiosk (android/kiosk)
# Both take android/common too. ./build.sh weather or ./build.sh kiosk builds one.
# Needs: a JDK 17 (JAVA_HOME or on PATH) and an Android SDK with build-tools;36.0.0
# and platforms;android-36 (ANDROID_HOME, default ~/Android/sdk).
set -euo pipefail
cd "$(dirname "$0")"

SDK="${ANDROID_HOME:-$HOME/Android/sdk}"
BT="$SDK/build-tools/36.0.0"
JAR="$SDK/platforms/android-36/android.jar"
if [ -z "${JAVA_HOME:-}" ] && ! command -v javac >/dev/null; then
    JAVA_HOME="$(ls -d "$HOME"/Android/jdk-17* 2>/dev/null | head -1)"
fi
[ -n "${JAVA_HOME:-}" ] && export PATH="$JAVA_HOME/bin:$PATH"
for f in "$BT/aapt2" "$BT/d8" "$BT/apksigner" "$JAR"; do
    [ -e "$f" ] || { echo "missing $f (see android/README.md, 'Building')" >&2; exit 1; }
done

# The signing key lives outside the repo. Keep it: an update must be signed by the same key.
KEYSTORE="${KIOSK_KEYSTORE:-$HOME/.cc0ac-weather/kiosk-release.jks}"
KEYPASS_FILE="$KEYSTORE.pass"
if [ ! -f "$KEYSTORE" ]; then
    mkdir -p "$(dirname "$KEYSTORE")"
    head -c 24 /dev/urandom | base64 | tr -d '/+=' > "$KEYPASS_FILE"
    chmod 600 "$KEYPASS_FILE"
    keytool -genkeypair -keystore "$KEYSTORE" -alias kiosk -keyalg RSA -keysize 3072 \
        -validity 36500 -dname "CN=CC0AC Weather Kiosk" \
        -storepass "$(cat "$KEYPASS_FILE")" -keypass "$(cat "$KEYPASS_FILE")" >/dev/null
    echo "made signing key $KEYSTORE"
fi

# One app: $1 its folder, $2 the file name. Leaves build/$2.apk; build/$1/ is its work.
build_app() {
    local app="$1" name="$2" w="build/$1"
    rm -rf "$w" && mkdir -p "$w/res" "$w/classes"
    "$BT/aapt2" compile --dir common/res -o "$w/res/"
    "$BT/aapt2" compile --dir "$app/res" -o "$w/res/"
    "$BT/aapt2" link -o "$w/unsigned.apk" -I "$JAR" --manifest "$app/AndroidManifest.xml" \
        --java "$w/gen" "$w"/res/*.flat
    javac -source 17 -target 17 -Xlint:-options -classpath "$JAR" -d "$w/classes" \
        $(find common/src "$app/src" "$w/gen" -name '*.java')
    "$BT/d8" --release --min-api 23 --lib "$JAR" --output "$w" $(find "$w/classes" -name '*.class')
    (cd "$w" && zip -qj unsigned.apk classes.dex)
    "$BT/zipalign" -f 4 "$w/unsigned.apk" "$w/aligned.apk"
    "$BT/apksigner" sign --ks "$KEYSTORE" --ks-pass "file:$KEYPASS_FILE" \
        --out "build/$name.apk" "$w/aligned.apk"
    "$BT/apksigner" verify "build/$name.apk"
    echo "built $(pwd)/build/$name.apk"
}

# The same app as an Android App Bundle, for Google Play: the same code, resources and
# key (Play takes it as the upload key). bundletool: https://github.com/google/bundletool
build_bundle() {
    local app="$1" name="$2" w="build/$1"
    BUNDLETOOL="${BUNDLETOOL:-$(ls "$HOME"/Android/bundletool/bundletool-all-*.jar 2>/dev/null | tail -1)}"
    if [ -z "$BUNDLETOOL" ]; then
        echo "no bundletool jar (BUNDLETOOL, or ~/Android/bundletool/): built the .apk only" >&2
        return 0
    fi
    "$BT/aapt2" link --proto-format -o "$w/proto.apk" -I "$JAR" --manifest "$app/AndroidManifest.xml" "$w"/res/*.flat
    rm -rf "$w/base" "$w/base.zip" && mkdir -p "$w/base/manifest" "$w/base/dex"
    (cd "$w/base" && unzip -q ../proto.apk && mv AndroidManifest.xml manifest/ && cp ../classes.dex dex/)
    (cd "$w/base" && zip -qr ../base.zip .)
    java -jar "$BUNDLETOOL" build-bundle --modules="$w/base.zip" --output="$w/unsigned.aab" --overwrite
    cp "$w/unsigned.aab" "build/$name.aab"
    jarsigner -sigalg SHA256withRSA -digestalg SHA-256 -keystore "$KEYSTORE" \
        -storepass:file "$KEYPASS_FILE" "build/$name.aab" kiosk >/dev/null
    jarsigner -verify "build/$name.aab" >/dev/null
    echo "built $(pwd)/build/$name.aab"
}

mkdir -p build
which="${1:-both}"
case "$which" in weather|kiosk|both) ;; *) echo "usage: build.sh [weather|kiosk]" >&2; exit 2 ;; esac
if [ "$which" != kiosk ]; then build_app weather cc0ac-weather; build_bundle weather cc0ac-weather; fi
if [ "$which" != weather ]; then build_app kiosk cc0ac-kiosk; fi
