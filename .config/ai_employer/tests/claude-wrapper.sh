#!/bin/bash
set -euo pipefail

repo=$(cd "$(dirname "$0")/../../.." && pwd)
jq_bin=$(command -v jq)
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
home="$scratch/home"
wrapper="$scratch/bin/claude"
versions="$home/.local/share/claude/versions"
fallback="$scratch/fallback"
mkdir -p "$(dirname "$wrapper")" "$versions" "$home/.local/bin" "$fallback"
cp "$repo/.config/ai_employer/bin/claude" "$wrapper"
printf '#!/bin/sh\nexit 0\n' > "$home/.local/bin/sync-ai-config"
chmod +x "$home/.local/bin/sync-ai-config"
ln -s "$wrapper" "$home/.local/bin/claude"
export HOME="$home"
export PATH="$home/.local/bin:$fallback:/usr/bin:/bin"

make_binary() {
    printf '#!/bin/sh\nprintf "%%s %%s\\n" "%s" "$1"\n' "$2" > "$1"
    chmod +x "$1"
}

expect_version() {
    local result
    result=$("$home/.local/bin/claude" --version) || exit 1
    if [[ "$result" != "$1 --version" ]]; then
        printf 'Expected %s, got %s\n' "$1 --version" "$result" >&2
        exit 1
    fi
}

expect_native_detection() {
    local os detect actual
    for os in macos linux; do
        detect=$("$jq_bin" -er --arg os "$os" \
            '.packages[] | select(.name == "claude") | .installer[$os].detect' \
            "$repo/packages.json")
        if bash -c "$detect"; then actual=installed; else actual=missing; fi
        if [[ "$actual" != "$1" ]]; then
            printf 'Expected %s native detection on %s, got %s\n' "$1" "$os" "$actual" >&2
            exit 1
        fi
    done
}

make_binary "$versions/2.1.326" previous
make_binary "$versions/2.1.319" oldest
touch -t 202601010101 "$versions/2.1.319"
touch -t 202601010102 "$versions/2.1.326"
: > "$versions/2.1.340"
touch -t 202601010103 "$versions/2.1.340"
expect_version previous
chmod +x "$versions/2.1.340"
expect_version previous
expect_native_detection installed

make_binary "$versions/2.1.340" newest
touch -t 202601010103 "$versions/2.1.340"
expect_version newest

rm "$versions/2.1.326" "$versions/2.1.319"
: > "$versions/2.1.340"
expect_native_detection missing
if output=$(PATH="$home/.local/bin:/usr/bin:/bin" "$home/.local/bin/claude" --version 2>&1) ||
   [[ "$output" != *"unable to find real 'claude' binary"* ]]; then
    printf 'Expected a missing-binary diagnostic, got %s\n' "$output" >&2
    exit 1
fi

make_binary "$fallback/claude" fallback
expect_version fallback
printf 'Claude wrapper and native detection tests passed.\n'
