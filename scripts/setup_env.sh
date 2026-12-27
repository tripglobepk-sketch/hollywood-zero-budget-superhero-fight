#!/usr/bin/env bash
# Install the free toolchain used to build the film.
#   * Blender 4.2 LTS (portable build, official download)
#   * MPFB 2.0.18 (MakeHuman Plugin For Blender, GPL, extensions.blender.org)
#   * MPFB CC0 asset packs (MakeHuman Community)
#   * Poly Haven CC0 HDRI + PBR textures
# Usage: scripts/setup_env.sh <tools_dir>
#   HZ_SKIP_MPFB=1  -> Blender only (render jobs do not need MPFB or the packs)
# On GitHub Actions Ubuntu runners Blender's system libraries are already present.
# On a bare container without libX11 this script extracts the needed .deb libraries
# into <tools_dir>/sysroot and prints the LD_LIBRARY_PATH to export.
set -euo pipefail
trap 'rc=$?; echo "::error title=setup_env::command failed at line $LINENO: $BASH_COMMAND (exit $rc)"' ERR

TOOLS="${1:-/tmp/hz_tools}"
mkdir -p "$TOOLS"

# Download a file and verify its archive integrity; retries cover flaky CDN replies.
fetch() {  # url dest mode(tar|zip)
  local url="$1" dest="$2" mode="$3" attempt
  for attempt in 1 2 3 4 5; do
    rm -f "$dest"
    curl -fsSL --retry 5 --retry-all-errors --retry-delay 3 --connect-timeout 20 --max-time 1200 -o "$dest" "$url" || true
    if [ -s "$dest" ]; then
      case "$mode" in
        tar) tar -tJf "$dest" >/dev/null 2>&1 && return 0 ;;
        zip) unzip -tq "$dest" >/dev/null 2>&1 && return 0 ;;
        *) return 0 ;;
      esac
    fi
    echo "   download attempt $attempt failed for $url, retrying"
    sleep 5
  done
  echo "::error title=setup_env::download failed after 5 attempts: $url"
  return 1
}

BLENDER_VER="4.2.23"
BLENDER_TAR="blender-${BLENDER_VER}-linux-x64.tar.xz"
BLENDER_URL="https://download.blender.org/release/Blender4.2/${BLENDER_TAR}"
MPFB_URL="https://extensions.blender.org/download/sha256:c075b3e9b94b8e5556a5f03f4653602d02ea306de08126e8f55ed6dee28a2dad/add-on-mpfb-v2.0.18.zip?repository=%2Fapi%2Fv1%2Fextensions%2F&blender_version_min=4.2.0"
PACK_BASE="https://files.makehumancommunity.org/asset_packs"
PACKS=(
  "makehuman_system_assets/makehuman_system_assets_cc0.zip"
  "suits05/suits05_cc0.zip"
  "skins01/skins01_cc0.zip"
  "system_eye_materials01/system_eye_materials01_cc0.zip"
  "system_hair_materials02/system_hair_materials02_cc0.zip"
)

# 1. Blender
if [ ! -x "$TOOLS/blender/blender" ]; then
  echo "== downloading Blender ${BLENDER_VER}"
  fetch "$BLENDER_URL" "$TOOLS/blender.tar.xz" tar
  tar -xf "$TOOLS/blender.tar.xz" -C "$TOOLS"
  mv "$TOOLS/blender-${BLENDER_VER}-linux-x64" "$TOOLS/blender"
  rm -f "$TOOLS/blender.tar.xz"
fi

# 1b. Optional: system libraries for bare containers (no root needed)
if ! LD_LIBRARY_PATH="${LD_LIBRARY_PATH:-}" ldd "$TOOLS/blender/blender" 2>/dev/null | grep -q "not found"; then
  echo "== Blender system libraries OK"
elif [ ! -d "$TOOLS/sysroot/usr/lib/x86_64-linux-gnu" ]; then
  echo "== extracting missing X11/GL libraries from Ubuntu .deb files"
  mkdir -p "$TOOLS/debs" "$TOOLS/sysroot" "$TOOLS/apt/etc" "$TOOLS/apt/state/lists/partial" "$TOOLS/apt/cache/archives/partial"
  printf 'deb http://archive.ubuntu.com/ubuntu noble main\ndeb http://archive.ubuntu.com/ubuntu noble-updates main\n' > "$TOOLS/apt/etc/sources.list"
  APT_OPTS=(-o Dir::Etc::sourcelist="$TOOLS/apt/etc/sources.list" -o Dir::Etc::sourceparts=- -o Dir::State="$TOOLS/apt/state" -o Dir::Cache="$TOOLS/apt/cache" -o APT::Get::List-Cleanup=0)
  apt-get "${APT_OPTS[@]}" update >/dev/null 2>&1 || true
  (cd "$TOOLS/debs" && apt-get "${APT_OPTS[@]}" download libgl1 libice6 libsm6 libx11-6 libxext6 libxfixes3 libxi6 libxrender1 libxxf86vm1 libxkbcommon0 libglx0 libglvnd0 libegl1 libxau6 libxdmcp6 libbsd0 libmd0 libxcb1 libxcb-randr0 libxcb-xfixes0 libxcb-render0 libxcb-shape0 libxcb-glx0 libxcb-present0 libxcb-sync1 libxshmfence1 libdrm2 >/dev/null 2>&1)
  for f in "$TOOLS"/debs/*.deb; do dpkg-deb -x "$f" "$TOOLS/sysroot"; done
fi
export LD_LIBRARY_PATH="$TOOLS/sysroot/usr/lib/x86_64-linux-gnu:$TOOLS/sysroot/lib/x86_64-linux-gnu:${LD_LIBRARY_PATH:-}"

# 2. MPFB extension (unzipped into a portable Blender user-resources dir)
export BLENDER_USER_RESOURCES="$TOOLS/bur"
if [ "${HZ_SKIP_MPFB:-0}" = "1" ]; then
  mkdir -p "$TOOLS/bur"
  echo "== toolchain ready in $TOOLS (render-only install)"
  "$TOOLS/blender/blender" --version | head -1
  exit 0
fi
EXT="$BLENDER_USER_RESOURCES/extensions/user_default/mpfb"
if [ ! -f "$EXT/blender_manifest.toml" ]; then
  echo "== installing MPFB 2.0.18"
  mkdir -p "$EXT" "$TOOLS/mpfb"
  fetch "$MPFB_URL" "$TOOLS/mpfb/addon-mpfb.zip" zip
  unzip -q -o "$TOOLS/mpfb/addon-mpfb.zip" -d "$EXT"
fi

# 3. MPFB asset packs -> MPFB user data dir
USERDATA="$BLENDER_USER_RESOURCES/extensions/.user/user_default/mpfb/data"
if [ ! -d "$USERDATA/clothes/culturalibre_heroine_suit_1" ]; then
  echo "== installing MPFB asset packs"
  mkdir -p "$USERDATA" "$TOOLS/mpfb"
  for p in "${PACKS[@]}"; do
    f="$TOOLS/mpfb/$(basename "$p")"
    [ -s "$f" ] && unzip -tq "$f" >/dev/null 2>&1 || fetch "$PACK_BASE/$p" "$f" zip
    unzip -q -o "$f" -d "$USERDATA"
  done
fi
# MPFB user dir must exist before Blender starts
mkdir -p "$USERDATA"

echo "== toolchain ready in $TOOLS"
echo "export LD_LIBRARY_PATH=\"$TOOLS/sysroot/usr/lib/x86_64-linux-gnu:$TOOLS/sysroot/lib/x86_64-linux-gnu:\${LD_LIBRARY_PATH:-}\""
echo "export BLENDER_USER_RESOURCES=\"$BLENDER_USER_RESOURCES\""
"$TOOLS/blender/blender" --version | head -1
