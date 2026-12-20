#!/usr/bin/env bash
# Range la clé privée de la GitHub App nabla-openclaw-devbox (docs/coder-agent.md).
#   bw-session run scripts/coder/store-github-app-key.sh vault <pem>    # pièce jointe Vaultwarden
#   scripts/coder/store-github-app-key.sh truenas <pem>                 # secret Compose de la devbox
#   scripts/coder/store-github-app-key.sh cleanup <pem>                 # supprime la copie locale
# N'affiche jamais la clé : seulement son empreinte SHA256 (celle de GitHub).
set -euo pipefail
action=${1:?usage: $0 vault|truenas|cleanup <pem>}
pem=${2:?pem manquant}
item_name=nabla/prod/openclaw-devbox-github-app
remote_path=/mnt/cpool/secrets/runtime/openclaw-devbox/github_app.pem

[ -s "$pem" ] || { echo "pem absent : $pem" >&2; exit 2; }
fingerprint="SHA256:$(openssl rsa -in "$pem" -pubout -outform DER 2>/dev/null | openssl sha256 -binary | openssl base64 -A)"
echo "empreinte=$fingerprint"

case "$action" in
  vault)
    : "${BW_SESSION:?lancer via bw-session run}"
    bw sync >/dev/null
    id=$(bw list items --search "$item_name" | jq -r --arg n "$item_name" '[.[] | select(.name == $n)][0].id // empty')
    if [ -z "$id" ]; then
      id=$(jq -n --arg n "$item_name" --arg f "$fingerprint" \
        '{type: 2, secureNote: {type: 0}, name: $n,
          notes: ("GitHub App nabla-openclaw-devbox (App ID 6305571). Clé privée en pièce jointe, empreinte " + $f)}' \
        | bw encode | bw create item | jq -r .id)
      echo "vaultwarden_item=created"
    else
      echo "vaultwarden_item=exists"
    fi
    if bw get item "$id" | jq -e --arg f "$(basename "$pem")" '.attachments // [] | any(.fileName == $f)' >/dev/null; then
      echo "vaultwarden_attachment=exists"
    else
      bw create attachment --file "$pem" --itemid "$id" >/dev/null
      echo "vaultwarden_attachment=created"
    fi
    ;;
  truenas)
    # Écriture atomique en 1001:1001 0400, sans passer la clé en argument.
    ssh -o BatchMode=yes truenas \
      "sudo -n install -o 1001 -g 1001 -m 0400 /dev/stdin $remote_path.new && \
       sudo -n mv -f $remote_path.new $remote_path && sudo -n stat -c 'truenas_pem=%U:%G %a' $remote_path" < "$pem"
    ;;
  cleanup)
    shred -u "$pem" 2>/dev/null || rm -f "$pem"
    echo "local_pem=removed"
    ;;
  *) echo "action inconnue : $action" >&2; exit 2 ;;
esac
