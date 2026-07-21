#!/usr/bin/env bash

set -uo pipefail

usage() {
    cat <<'EOF'
Usage: sync-skills.sh [options]

Create Codex skill links from this repository's skills directory.

Options:
  --source-skills PATH  Source directory (default: <project>/skills)
  --codex-skills PATH   Destination directory (default: ~/.codex/skills)
  --prune               Remove stale, non-hidden skill links
  --what-if             Show planned changes without applying them
  -h, --help            Show this help
EOF
}

die() {
    printf 'error: %s\n' "$*" >&2
    exit 1
}

warn() {
    printf 'warning: %s\n' "$*" >&2
}

absolute_path() {
    case "$1" in
        /*) printf '%s\n' "$1" ;;
        *) printf '%s/%s\n' "$PWD" "$1" ;;
    esac
}

source_has_name() {
    local candidate=$1
    local index=0

    while (( index < source_skill_count )); do
        if [[ "${source_skill_names[index]}" == "$candidate" ]]; then
            return 0
        fi
        index=$((index + 1))
    done
    return 1
}

script_dir=$(cd -P -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd) || die 'Cannot resolve script directory'
project_root=$(cd -P -- "$script_dir/../.." && pwd) || die 'Cannot resolve project root'

[[ -n ${HOME:-} ]] || die 'HOME is not set'

source_skills="$project_root/skills"
codex_skills="$HOME/.codex/skills"
prune=0
what_if=0

while (( $# > 0 )); do
    case "$1" in
        --source-skills)
            (( $# >= 2 )) || die '--source-skills requires a path'
            source_skills=$2
            shift 2
            ;;
        --source-skills=*)
            source_skills=${1#*=}
            shift
            ;;
        --codex-skills)
            (( $# >= 2 )) || die '--codex-skills requires a path'
            codex_skills=$2
            shift 2
            ;;
        --codex-skills=*)
            codex_skills=${1#*=}
            shift
            ;;
        --prune)
            prune=1
            shift
            ;;
        --what-if)
            what_if=1
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        --)
            shift
            (( $# == 0 )) || die "unexpected argument: $1"
            ;;
        *)
            die "unknown option: $1"
            ;;
    esac
done

[[ -n $source_skills ]] || die '--source-skills cannot be empty'
[[ -n $codex_skills ]] || die '--codex-skills cannot be empty'
[[ -d $source_skills ]] || die "Source skills directory does not exist: $(absolute_path "$source_skills")"

source_root=$(cd -P -- "$source_skills" && pwd) || die "Cannot resolve source directory: $source_skills"
codex_root_exists=0

if [[ -d $codex_skills ]]; then
    codex_root=$(cd -P -- "$codex_skills" && pwd) || die "Cannot resolve destination directory: $codex_skills"
    codex_root_exists=1
elif [[ -e $codex_skills || -L $codex_skills ]]; then
    die "Codex skills path is not a directory: $(absolute_path "$codex_skills")"
elif (( what_if )); then
    codex_root=$(absolute_path "$codex_skills")
else
    mkdir -p -- "$codex_skills" || die "Cannot create destination directory: $codex_skills"
    codex_root=$(cd -P -- "$codex_skills" && pwd) || die "Cannot resolve destination directory: $codex_skills"
    codex_root_exists=1
fi

created=0
kept=0
skipped=0
errors=0
source_skill_count=0
source_skill_names=()

shopt -s dotglob nullglob nocasematch
for source in "$source_root"/*; do
    [[ -d $source ]] || continue
    name=${source##*/}

    if [[ $name == .* ]]; then
        skipped=$((skipped + 1))
        printf 'skip hidden: %s\n' "$name"
        continue
    fi

    if [[ ! -f $source/SKILL.md ]]; then
        skipped=$((skipped + 1))
        printf 'skip no SKILL.md: %s\n' "$name"
        continue
    fi

    source_skill_names[source_skill_count]=$name
    source_skill_count=$((source_skill_count + 1))
    dest="$codex_root/$name"

    if (( codex_root_exists )) && [[ -e $dest || -L $dest ]]; then
        if [[ -L $dest && -d $dest ]]; then
            source_target=$(cd -P -- "$source" && pwd)
            dest_target=$(cd -P -- "$dest" && pwd)
            if [[ $dest_target == "$source_target" ]]; then
                kept=$((kept + 1))
                printf 'keep: %s\n' "$name"
                continue
            fi
            warn "skip existing symlink with different target: $dest -> $(readlink "$dest")"
        elif [[ -L $dest ]]; then
            warn "skip existing broken or non-directory symlink: $dest -> $(readlink "$dest")"
        else
            warn "skip existing non-symlink path: $dest"
        fi
        errors=$((errors + 1))
        continue
    fi

    if (( what_if )); then
        printf 'would create: %s -> %s\n' "$dest" "$source"
        created=$((created + 1))
    elif ln -s -- "$source" "$dest"; then
        created=$((created + 1))
        printf 'create: %s\n' "$name"
    else
        warn "failed to create symlink: $dest -> $source"
        errors=$((errors + 1))
    fi
done

if (( prune && codex_root_exists )); then
    for entry in "$codex_root"/*; do
        name=${entry##*/}
        [[ $name == .* ]] && continue
        [[ -L $entry ]] || continue
        if [[ -e $entry && ! -d $entry ]]; then
            continue
        fi
        source_has_name "$name" && continue

        if (( what_if )); then
            printf 'would prune: %s\n' "$name"
        elif rm -- "$entry"; then
            printf 'prune: %s\n' "$name"
        else
            warn "failed to prune symlink: $entry"
            errors=$((errors + 1))
        fi
    done
fi

printf 'Done. created=%d kept=%d skipped=%d errors=%d\n' "$created" "$kept" "$skipped" "$errors"
(( errors == 0 )) || exit 1
