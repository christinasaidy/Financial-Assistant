#!/usr/bin/env bash
# Serve a fine-tuned model on a RunPod "PyTorch" pod from its saved adapter, for an evaluation (2026-11-14).
#
#   cd /workspace/bundle
#   ADAPTER=ft5-adapter.tgz MODEL_NAME=ft5 setsid nohup bash merge_and_serve.sh > /root/serve.out 2>&1 &
#   tail -f /root/serve.out                                            # then: tail -f /root/vllm.log
#
# ADAPTER and MODEL_NAME have no defaults, so fine-tune 4 can never be served by mistake under fine-tune 5's name
# (pre-flight check, 2026-11-24). The model is merged into /root/MODEL_NAME and served under MODEL_NAME; the md5 of
# the adapter actually served is printed, to compare with the one recorded on the laptop.
#
# The bundle holds the adapter, merge.py, serve.sh and key.txt, the API key made on the laptop, so nothing has to be
# typed or pasted. Same environment as finetune.sh and serve.sh (/root/venv, vLLM 0.33.0), so the model is served as
# it was trained.
set -euo pipefail
cd "$(dirname "$0")"
VLLM_VERSION="0.33.0"
PEFT_VERSION="0.21.3"
ADAPTER="${ADAPTER:?set ADAPTER to the adapter file, e.g. ADAPTER=ft5-adapter.tgz}"
MODEL_NAME="${MODEL_NAME:?set MODEL_NAME to the name to serve it under, e.g. MODEL_NAME=ft5}"
MERGED="/root/${MODEL_NAME}"

if [ ! -x /root/venv/bin/vllm ]; then
  python3 -m venv /root/venv || { apt-get update && apt-get install -y python3.12-venv && python3 -m venv /root/venv; }
  /root/venv/bin/pip install "vllm==${VLLM_VERSION}"
fi
/root/venv/bin/pip freeze --exclude-editable | grep -E "^[A-Za-z0-9_.-]+==" | grep -viE "^(peft|accelerate)==" > /root/constraints.txt
/root/venv/bin/pip install -q -c /root/constraints.txt "peft==${PEFT_VERSION}" accelerate
export PATH="/root/venv/bin:${PATH}"
unset HF_HOME  # the pod's own disk, as in serve.sh

ADAPTER_DIR="/root/adapter-${MODEL_NAME}"
rm -rf "${ADAPTER_DIR}" && mkdir -p "${ADAPTER_DIR}"
tar xzf "${ADAPTER}" -C "${ADAPTER_DIR}"
SERVED_MD5="$(md5sum "${ADAPTER_DIR}/adapter/adapter_model.safetensors" | cut -d' ' -f1)"
# Merge again unless this folder was merged from this very adapter.
if [ ! -f "${MERGED}/config.json" ] || [ "$(cat "${MERGED}/adapter.md5" 2>/dev/null)" != "${SERVED_MD5}" ]; then
  rm -rf "${MERGED}"
  python merge.py --adapter "${ADAPTER_DIR}/adapter" --out "${MERGED}"
  echo "${SERVED_MD5}" > "${MERGED}/adapter.md5"
fi
echo "Serving ${MODEL_NAME}: adapter_model.safetensors md5 ${SERVED_MD5}"

VLLM_KEY="$(tr -d '\r\n' < key.txt)"
export VLLM_KEY
bash serve.sh "${MERGED}" --language-model-only --served-model-name "${MODEL_NAME}"
echo "Follow the server with: tail -f /root/vllm.log   (ready at 'Application startup complete')"
