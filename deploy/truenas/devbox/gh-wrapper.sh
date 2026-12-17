#!/bin/sh
# gh wrapper: SSH sessions do not inherit the container environment, so the
# fine-grained token is read from the read-only Compose secret at each call.
set -eu
if [ -s /run/secrets/github_token ]; then
  GH_TOKEN=$(cat /run/secrets/github_token)
  export GH_TOKEN
fi
export GH_PROMPT_DISABLED=1 GH_NO_UPDATE_NOTIFIER=1
# PRs from the devbox stay Draft and only the owner marks them Ready or merges:
# on 27/11 a roadmap pass opened fastapi-sample#460 as Ready despite its skill.
# shortcut: a guardrail against model slips, not a boundary (`gh api` is not
# filtered); the token's own permissions are the boundary.
case "${1:-} ${2:-}" in
  "pr ready" | "pr merge")
    echo "gh $1 $2: refusé sur la devbox, réservé au propriétaire" >&2
    exit 1
    ;;
  "pr create")
    shift 2
    # 16/12, fastapi-sample#559: body = a copied instructions file, commit with
    # [skip ci], hand-edited generated JSON. The body is a file pass-triage checks.
    body="" draft=""
    prev=""
    for arg in "$@"; do
      case $prev in -F | --body-file) body=$arg ;; esac
      case $arg in
        --body-file=*) body=${arg#--body-file=} ;;
        -b | --body | --body=* | -f | --fill | --fill-first | --fill-verbose | -w | --web)
          echo "gh pr create $arg: refusé, corps vérifié obligatoire via --body-file" >&2
          exit 1
          ;;
        -d | --draft) draft=1 ;;
      esac
      prev=$arg
    done
    if [ -z "$body" ]; then
      echo "gh pr create: --body-file obligatoire sur la devbox" >&2
      exit 1
    fi
    python3 /home/coder/bin/pass-triage pr-guard "$body" || exit 1
    if [ -n "$draft" ]; then exec /usr/bin/gh pr create "$@"; fi
    exec /usr/bin/gh pr create --draft "$@"
    ;;
esac
exec /usr/bin/gh "$@"
