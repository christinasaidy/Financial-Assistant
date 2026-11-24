#!/usr/bin/env bash
# Run on the LAPTOP during a training run, every couple of hours: copies the newest checkpoint's adapter from the pod
# and checks its md5, so a stopped pod costs the hours since the last copy, not the whole run (the pods have no
# lasting storage; fine-tune 3 was lost that way).
#
#   bash deploy/finetune/fetch_checkpoint.sh HOST PORT [RUN_NAME]      # e.g. 64.247.201.41 13697 ft5
#
# Saved in Desktop/fyp_models/checkpoints/RUN_NAME/, outside the repo. Nothing on the pod is changed except a
# tar file in /root.
set -euo pipefail
HOST="${1:?the pod's IP}"
PORT="${2:?the pod's SSH port}"
RUN_NAME="${3:-ft5}"
SSH=(ssh -o ConnectTimeout=20 -i ~/.ssh/id_ed25519 -p "${PORT}" "root@${HOST}")
DEST="${HOME}/Desktop/fyp_models/checkpoints/${RUN_NAME}"  # outside the repo, with the other bundles
mkdir -p "${DEST}"

LATEST="$("${SSH[@]}" "ls -d /root/${RUN_NAME}/checkpoints/checkpoint-* 2>/dev/null | sort -V | tail -1")"
[ -n "${LATEST}" ] || { echo "No checkpoint on the pod yet."; exit 1; }
NAME="$(basename "${LATEST}")"
"${SSH[@]}" "cd ${LATEST} && tar czf /root/${NAME}.tgz adapter_model.safetensors adapter_config.json trainer_state.json \
  && md5sum /root/${NAME}.tgz | cut -d' ' -f1"  > "${DEST}/${NAME}.tgz.md5"
scp -o ConnectTimeout=20 -i ~/.ssh/id_ed25519 -P "${PORT}" "root@${HOST}:/root/${NAME}.tgz" "${DEST}/"
HERE="$(md5sum "${DEST}/${NAME}.tgz" | cut -d' ' -f1)"
if [ "${HERE}" = "$(cat "${DEST}/${NAME}.tgz.md5")" ]; then
  echo "Saved ${NAME} in ${DEST} (md5 ${HERE}, matches the pod)."
else
  echo "MD5 MISMATCH for ${NAME}: copy it again." && exit 1
fi
