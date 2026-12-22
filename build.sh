#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ ${1:-rattle} == rattle ]]; then bash tools/platform.sh; fi
version=$(cat VERSION)
[[ $version =~ ^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$ ]] || { echo "invalid VERSION" >&2; exit 1; }
mkdir -p bin
# Version is shared by both compilers. Leave the source tree untouched.
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
printf 'pub const VERSION: &str = "%s";\n' "$version" > "$tmp/version.rs"
case ${1:-rattle} in
  rattle)
    cp -r src proofs "$tmp/"
    mv "$tmp/version.rs" "$tmp/src/version.rt"
    rattle-run --proved --build-only --threads 2 --release --name rattleproject -o bin/rattleproject.new "$tmp"
    [[ $(bin/rattleproject.new --version) == "rattleproject $version" ]]
    mv bin/rattleproject.new bin/rattleproject ;;
  rust)
    # Emit the common executable subset for a direct compiler comparison.
    for rtpath in src/*.rt; do
      sed -E '/^#!\[dialect\(/d; /^#\[total\]/d; /^    ensures /d' "$rtpath" > "$tmp/$(basename "$rtpath" .rt).rs"
    done
    rustc --edition 2024 -C opt-level=3 -C panic=abort --crate-name rattleproject "$tmp/main.rs" -o bin/rattleproject-rust.new
    [[ $(bin/rattleproject-rust.new --version) == "rattleproject $version" ]]
    mv bin/rattleproject-rust.new bin/rattleproject-rust ;;
  *) echo "usage: bash build.sh [rattle|rust]" >&2; exit 2 ;;
esac
