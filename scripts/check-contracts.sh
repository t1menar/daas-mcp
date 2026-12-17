#!/usr/bin/env bash
# Сверяет src/daas_mcp/schemas/*.json с docs/contracts/mcp на теге или sha из spec.lock.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

if [[ ! -f spec.lock ]]; then
  echo "spec.lock не найден" >&2
  exit 1
fi

repo=""
tag=""
sha=""
commit=""
seen_repo=0
seen_tag=0
seen_sha=0
seen_commit=0

while IFS= read -r line || [[ -n "$line" ]]; do
  line="${line%$'\r'}"
  case "$line" in
    "")
      continue
      ;;
    repo=*)
      seen_repo=$((seen_repo + 1))
      repo="${line#repo=}"
      ;;
    tag=*)
      seen_tag=$((seen_tag + 1))
      tag="${line#tag=}"
      ;;
    sha=*)
      seen_sha=$((seen_sha + 1))
      sha="${line#sha=}"
      ;;
    commit=*)
      seen_commit=$((seen_commit + 1))
      commit="${line#commit=}"
      ;;
    *)
      echo "spec.lock: неизвестная строка" >&2
      exit 1
      ;;
  esac
done < spec.lock

if [[ "$seen_repo" -ne 1 || -z "$repo" ]]; then
  echo "spec.lock: нужна одна строка repo=" >&2
  exit 1
fi
case "$repo" in
  https://github.com/*) ;;
  *)
    echo "spec.lock: repo= должен быть https://github.com/..." >&2
    exit 1
    ;;
esac
if [[ "$seen_tag" -gt 1 || "$seen_sha" -gt 1 || "$seen_commit" -gt 1 ]]; then
  echo "spec.lock: повтор ключа" >&2
  exit 1
fi
if [[ "$seen_tag" -eq 1 && "$seen_sha" -eq 1 ]]; then
  echo "spec.lock: допустим только tag= или только sha=" >&2
  exit 1
fi
if [[ "$seen_tag" -eq 0 && "$seen_sha" -eq 0 ]]; then
  echo "spec.lock: нет tag= и нет sha=" >&2
  exit 1
fi
if [[ "$seen_tag" -eq 1 && -z "$tag" ]]; then
  echo "spec.lock: пустой tag=" >&2
  exit 1
fi
if [[ "$seen_sha" -eq 1 && ${#sha} -lt 40 ]]; then
  echo "spec.lock: sha= должен быть полным" >&2
  exit 1
fi
if [[ "$seen_commit" -eq 1 && ${#commit} -lt 40 ]]; then
  echo "spec.lock: commit= должен быть полным" >&2
  exit 1
fi

export GIT_TERMINAL_PROMPT=0

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

resolve_expected() {
  if [[ -n "$tag" ]]; then
    local peeled
    peeled="$(git ls-remote "$repo" "refs/tags/${tag}^{}" | awk 'NR==1 { print $1 }')"
    if [[ -n "$peeled" ]]; then
      printf '%s\n' "$peeled"
      return
    fi
    git ls-remote "$repo" "refs/tags/${tag}" | awk 'NR==1 { print $1 }'
    return
  fi
  printf '%s\n' "$sha"
}

spec_dir="${SPEC_DIR:-$root/spec}"
if [[ ! -d "$spec_dir/docs/contracts/mcp" ]]; then
  spec_dir="$tmp/spec"
  if [[ -n "$tag" ]]; then
    git -c advice.detachedHead=false clone --quiet --depth 1 --branch "$tag" "$repo" "$spec_dir"
  else
    git init -q "$spec_dir"
    git -C "$spec_dir" remote add origin "$repo"
    git -C "$spec_dir" fetch --depth 1 origin "$sha"
    git -C "$spec_dir" checkout --detach --quiet FETCH_HEAD
  fi
fi

expected="$(resolve_expected)"
actual="$(git -C "$spec_dir" rev-parse HEAD)"
if [[ -z "$expected" || "$actual" != "$expected" ]]; then
  echo "каталог спеки ($actual) не совпадает с spec.lock ($expected)" >&2
  exit 1
fi
if [[ -n "$commit" && "$actual" != "$commit" ]]; then
  echo "spec.lock commit=$commit, HEAD спеки $actual" >&2
  exit 1
fi
if [[ -n "$tag" ]]; then
  echo "spec.lock: tag=$tag commit=$actual"
else
  echo "spec.lock: sha=$actual"
fi

python3 - "$spec_dir/docs/contracts/mcp" "$root/src/daas_mcp/schemas" "$tmp" <<'PY'
import sys
from pathlib import Path

spec = Path(sys.argv[1])
local = Path(sys.argv[2])
dest = Path(sys.argv[3])
spec_names = sorted(path.name for path in spec.glob("*.json"))
if local.is_dir():
    local_names = sorted(path.name for path in local.glob("*.json"))
else:
    local_names = []
spec_text = "\n".join(spec_names) + ("\n" if spec_names else "")
local_text = "\n".join(local_names) + ("\n" if local_names else "")
(dest / "spec-names.txt").write_text(spec_text, encoding="utf-8")
(dest / "local-names.txt").write_text(local_text, encoding="utf-8")
if not spec_names:
    raise SystemExit("в спеке нет json-схем MCP")
PY

status=0
diff -u "$tmp/spec-names.txt" "$tmp/local-names.txt" || status=1
if [[ "$status" -ne 0 ]]; then
  echo "набор схем не совпал со спекой" >&2
  exit "$status"
fi

while IFS= read -r name; do
  [[ -z "$name" ]] && continue
  diff -u "$spec_dir/docs/contracts/mcp/$name" "$root/src/daas_mcp/schemas/$name" || status=1
done < "$tmp/spec-names.txt"

if [[ "$status" -ne 0 ]]; then
  echo "схемы не совпали со спекой" >&2
  exit "$status"
fi
echo "схемы MCP совпали"
