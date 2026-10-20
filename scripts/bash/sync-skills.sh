#!/usr/bin/env bash

set -uo pipefail

usage() {
    cat <<'EOF'
Usage: sync-skills.sh [options]

Create Codex and Claude Code skill links from this repository's skills directory.

Options:
  --source-skills PATH  Source directory (default: <project>/skills)
  --codex-skills PATH   Codex destination (default: ~/.codex/skills)
  --claude-skills PATH  Claude Code destination (default: ~/.claude/skills)
  --prune               Remove stale links managed by this source directory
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

normalize_absolute_path() {
    local input=$1
    local absolute
    local component
    local index
    local -a components=()
    local -a normalized=()

    case "$input" in
        /*) absolute=$input ;;
        *) absolute=$PWD/$input ;;
    esac

    IFS='/' read -r -a components <<< "$absolute"
    for component in "${components[@]}"; do
        case "$component" in
            ''|.) ;;
            ..)
                index=${#normalized[@]}
                if (( index > 0 )); then
                    unset 'normalized[index-1]'
                fi
                ;;
            *) normalized[${#normalized[@]}]=$component ;;
        esac
    done

    if (( ${#normalized[@]} == 0 )); then
        printf '/\n'
        return
    fi

    local IFS=/
    printf '/%s\n' "${normalized[*]}"
}

source_has_name() {
    local candidate=$1
    local index=0

    while (( index < source_skill_count )); do
        if [[ ${source_skill_names[index]} == "$candidate" ]]; then
            return 0
        fi
        index=$((index + 1))
    done
    return 1
}

stored_link_target() {
    local entry=$1
    local raw_target
    local entry_parent

    raw_target=$(readlink "$entry") || return 1
    case "$raw_target" in
        /*) normalize_absolute_path "$raw_target" ;;
        *)
            entry_parent=${entry%/*}
            normalize_absolute_path "$entry_parent/$raw_target"
            ;;
    esac
}

inspect_target_root() {
    local index=$1
    local configured_root=$2
    local label=${platform_labels[index]}
    local resolved_root

    if [[ -d $configured_root ]]; then
        resolved_root=$(cd -P -- "$configured_root" && pwd) || {
            warn "[$label] cannot resolve destination directory: $configured_root"
            errors=$((errors + 1))
            target_roots[index]=$(normalize_absolute_path "$configured_root")
            target_exists[index]=0
            return
        }
        target_roots[index]=$resolved_root
        target_exists[index]=1
        if [[ $resolved_root == "$source_root" ]]; then
            target_linked[index]=1
            kept=$((kept + 1))
            printf '[%s] keep: skills root %s already resolves to %s\n' "$label" "$configured_root" "$source_root"
        fi
    elif [[ -e $configured_root || -L $configured_root ]]; then
        warn "[$label] skills path is not a directory: $(normalize_absolute_path "$configured_root")"
        errors=$((errors + 1))
        target_roots[index]=$(normalize_absolute_path "$configured_root")
        target_exists[index]=0
    else
        target_roots[index]=$(normalize_absolute_path "$configured_root")
        target_exists[index]=0
    fi
}

preflight_destination() {
    local platform_index=$1
    local source_index=$2
    local label=${platform_labels[platform_index]}
    local root=${target_roots[platform_index]}
    local root_exists=${target_exists[platform_index]}
    local name=${source_skill_names[source_index]}
    local source=${source_skill_paths[source_index]}
    local destination=$root/$name
    local source_target
    local destination_target

    (( target_linked[platform_index] )) && return

    if (( root_exists )) && [[ -e $destination || -L $destination ]]; then
        if [[ -L $destination && -d $destination ]]; then
            source_target=$(cd -P -- "$source" && pwd)
            destination_target=$(cd -P -- "$destination" && pwd)
            if [[ $destination_target == "$source_target" ]]; then
                kept=$((kept + 1))
                printf '[%s] keep: %s\n' "$label" "$name"
                return
            fi
            warn "[$label] existing link has different target: $destination -> $(readlink "$destination")"
        elif [[ -L $destination ]]; then
            warn "[$label] existing broken or non-directory link blocks sync: $destination -> $(readlink "$destination")"
        else
            warn "[$label] existing non-link path blocks sync: $destination"
        fi
        errors=$((errors + 1))
        return
    fi

    create_platforms[${#create_platforms[@]}]=$platform_index
    create_names[${#create_names[@]}]=$name
    create_sources[${#create_sources[@]}]=$source
    create_destinations[${#create_destinations[@]}]=$destination
}

preflight_prune() {
    local platform_index=$1
    local label=${platform_labels[platform_index]}
    local root=${target_roots[platform_index]}
    local entry
    local name
    local target
    local target_parent

    (( target_exists[platform_index] )) || return
    (( target_linked[platform_index] )) && return

    for entry in "$root"/*; do
        name=${entry##*/}
        [[ $name == .* ]] && continue
        [[ -L $entry ]] || continue
        source_has_name "$name" && continue

        if ! target=$(stored_link_target "$entry"); then
            warn "[$label] keep unmanaged link with unreadable target: $entry"
            continue
        fi
        target_parent=${target%/*}
        [[ -n $target_parent ]] || target_parent=/

        if [[ $target_parent != "$source_root" ]]; then
            warn "[$label] keep unmanaged link: $entry -> $(readlink "$entry")"
            continue
        fi

        prune_platforms[${#prune_platforms[@]}]=$platform_index
        prune_names[${#prune_names[@]}]=$name
        prune_entries[${#prune_entries[@]}]=$entry
    done
}

script_dir=$(cd -P -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd) || die 'Cannot resolve script directory'
project_root=$(cd -P -- "$script_dir/../.." && pwd) || die 'Cannot resolve project root'

[[ -n ${HOME:-} ]] || die 'HOME is not set'

source_skills=$project_root/skills
codex_skills=$HOME/.codex/skills
claude_skills=$HOME/.claude/skills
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
        --claude-skills)
            (( $# >= 2 )) || die '--claude-skills requires a path'
            claude_skills=$2
            shift 2
            ;;
        --claude-skills=*)
            claude_skills=${1#*=}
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
[[ -n $claude_skills ]] || die '--claude-skills cannot be empty'
[[ -d $source_skills ]] || die "Source skills directory does not exist: $(normalize_absolute_path "$source_skills")"

source_root=$(cd -P -- "$source_skills" && pwd) || die "Cannot resolve source directory: $source_skills"

created=0
kept=0
pruned=0
skipped=0
errors=0
source_skill_count=0
source_skill_names=()
source_skill_paths=()
platform_labels=('Codex' 'Claude Code')
target_roots=()
target_exists=()
target_linked=(0 0)
target_ready=(0 0)
create_platforms=()
create_names=()
create_sources=()
create_destinations=()
prune_platforms=()
prune_names=()
prune_entries=()

inspect_target_root 0 "$codex_skills"
inspect_target_root 1 "$claude_skills"

if [[ ${target_roots[0]} == "${target_roots[1]}" ]]; then
    warn 'Codex and Claude Code destinations must be different directories'
    errors=$((errors + 1))
fi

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
    source_skill_paths[source_skill_count]=$source
    source_skill_count=$((source_skill_count + 1))
done

index=0
while (( index < source_skill_count )); do
    preflight_destination 0 "$index"
    preflight_destination 1 "$index"
    index=$((index + 1))
done

if (( prune )); then
    preflight_prune 0
    preflight_prune 1
fi

if (( errors > 0 )); then
    printf 'Done. created=0 kept=%d pruned=0 skipped=%d errors=%d\n' "$kept" "$skipped" "$errors"
    exit 1
fi

if (( what_if )); then
    index=0
    while (( index < ${#create_names[@]} )); do
        printf '[%s] would create: %s -> %s\n' \
            "${platform_labels[create_platforms[index]]}" \
            "${create_destinations[index]}" \
            "${create_sources[index]}"
        index=$((index + 1))
    done

    index=0
    while (( index < ${#prune_names[@]} )); do
        printf '[%s] would prune: %s\n' \
            "${platform_labels[prune_platforms[index]]}" \
            "${prune_names[index]}"
        index=$((index + 1))
    done

    printf 'Done. created=%d kept=%d pruned=%d skipped=%d errors=0\n' \
        "${#create_names[@]}" "$kept" "${#prune_names[@]}" "$skipped"
    exit 0
fi

index=0
while (( index < 2 )); do
    if (( target_linked[index] )); then
        :
    elif (( target_exists[index] )); then
        target_ready[index]=1
    elif mkdir -p -- "${target_roots[index]}"; then
        target_ready[index]=1
    else
        warn "[${platform_labels[index]}] cannot create destination directory: ${target_roots[index]}"
        errors=$((errors + 1))
    fi
    index=$((index + 1))
done

index=0
while (( index < ${#create_names[@]} )); do
    platform_index=${create_platforms[index]}
    if (( target_ready[platform_index] )); then
        if ln -s -- "${create_sources[index]}" "${create_destinations[index]}"; then
            created=$((created + 1))
            printf '[%s] create: %s\n' "${platform_labels[platform_index]}" "${create_names[index]}"
        else
            warn "[${platform_labels[platform_index]}] failed to create link: ${create_destinations[index]} -> ${create_sources[index]}"
            errors=$((errors + 1))
        fi
    fi
    index=$((index + 1))
done

index=0
while (( index < ${#prune_names[@]} )); do
    platform_index=${prune_platforms[index]}
    if (( target_ready[platform_index] )); then
        if rm -- "${prune_entries[index]}"; then
            pruned=$((pruned + 1))
            printf '[%s] prune: %s\n' "${platform_labels[platform_index]}" "${prune_names[index]}"
        else
            warn "[${platform_labels[platform_index]}] failed to prune link: ${prune_entries[index]}"
            errors=$((errors + 1))
        fi
    fi
    index=$((index + 1))
done

printf 'Done. created=%d kept=%d pruned=%d skipped=%d errors=%d\n' \
    "$created" "$kept" "$pruned" "$skipped" "$errors"
(( errors == 0 )) || exit 1
