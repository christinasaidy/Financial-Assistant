#!/usr/bin/env bash
# Fine-tune the small model with LoRA on a RunPod "PyTorch" pod, from the uploaded bundle (decided 2026-11-08).
#
#   cd /workspace/bundle
#   bash finetune.sh check     # 5 steps and a merge, to see it all works (a few minutes)
#   (every run first prints the longest example in real tokens and stops before loading the model if any is
#   over 8,192; the check run trains on the longest examples, so it needs the memory the real run will)
#   setsid nohup bash finetune.sh trial > /root/run.out 2>&1 &   # a 15% slice of the data, then merged (about
#   20 minutes): serve it and run the test sets before paying for the real run (pre-flight check, 2026-11-24)
#   setsid nohup bash finetune.sh > /root/run.out 2>&1 &    # the real run, detached from the browser terminal
#   tail -c 400 /root/train.log
#
# The real run saves a checkpoint every 100 steps and keeps them all; if it stops part way, the same command carries
# on from the last one (2026-11-15: a dropped browser terminal once killed a run that saved nothing, at step 405).
# The pod has no lasting storage: copy a checkpoint to the laptop every couple of hours (fetch_checkpoint.sh, run on
# the laptop), and download the packed adapter (printed at the end) and check its md5 BEFORE stopping the pod.
#
# Batch size: keep the default 2 x 8 (16 examples per update) on an H100. Fine-tune 5's chats are about twice as long
# as fine-tune 4's, and 4 x 4 or 8 x 2 run out of memory at that length (pre-flight check, 2026-11-24).
#
# Continuing an earlier adapter (2026-12-02: ft6, then the repair lines with old data mixed in):
#   FROM_ADAPTER=ft6-adapter.tgz LR=5e-5 EPOCHS_OVERRIDE=1 RUN_NAME=ft7 setsid nohup bash finetune.sh > /root/run.out 2>&1 &
# FROM_ADAPTER is the packed adapter (as this script packs it) sitting in the bundle; it is unpacked and trained further
# on the same base commit (BASE_REVISION, pinned: Qwen/Qwen3.5-4B has not changed on the Hub since 2026-03-02).
#
# It uses the same environment as serve.sh (/root/venv with vLLM 0.33.0, whose transformers already knows Qwen3.5),
# plus peft and accelerate, installed so they cannot change any package vLLM pinned.
set -euo pipefail
cd "$(dirname "$0")"
VLLM_VERSION="0.33.0"
PEFT_VERSION="0.21.3"  # what fine-tunes 2 and 4 used (their adapter_config.json)
RUN_NAME="${RUN_NAME:-ft10}"
BASE_REVISION="${BASE_REVISION:-851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a}"
EPOCHS=()
if [ -n "${EPOCHS_OVERRIDE:-}" ]; then
  EPOCHS=(--epochs "${EPOCHS_OVERRIDE}")
fi
if [ "${1:-}" = "trial" ]; then
  RUN_NAME="${RUN_NAME}-trial"
  EPOCHS=(--epochs 0.15)  # a random 15% (not --max-steps, which takes the longest examples only)
fi
CONTINUE=(--revision "${BASE_REVISION}")
if [ -n "${FROM_ADAPTER:-}" ]; then
  rm -rf /root/from-adapter && mkdir -p /root/from-adapter
  tar xzf "${FROM_ADAPTER}" -C /root/from-adapter
  echo "continuing ${FROM_ADAPTER}: adapter_model.safetensors md5 $(md5sum /root/from-adapter/adapter/adapter_model.safetensors | cut -d' ' -f1)"
  CONTINUE+=(--from-adapter /root/from-adapter/adapter)
fi
if [ -n "${LR:-}" ]; then
  CONTINUE+=(--lr "${LR}")
fi
OUT="/root/${RUN_NAME}"

if [ ! -x /root/venv/bin/vllm ]; then
  python3 -m venv /root/venv || { apt-get update && apt-get install -y python3.12-venv && python3 -m venv /root/venv; }
  /root/venv/bin/pip install "vllm==${VLLM_VERSION}"
fi
# Everything already installed stays at its version: torch, transformers and the rest that vLLM chose.
/root/venv/bin/pip freeze --exclude-editable | grep -E "^[A-Za-z0-9_.-]+==" | grep -viE "^(peft|accelerate)==" > /root/constraints.txt
/root/venv/bin/pip install -q -c /root/constraints.txt "peft==${PEFT_VERSION}" accelerate
# Qwen3.5's fast linear-attention kernels: 33 s per step without them, 16 s with (measured 2026-11-09).
# --no-deps so they cannot change the torch or transformers that vLLM pinned.
/root/venv/bin/pip install -q --no-deps fla-core==0.6.0 flash-linear-attention==0.6.0
# causal-conv1d: about twice as fast again on an H100. At most 25 minutes; without it the run is slower, not broken.
if ! timeout 1500 bash speedup.sh; then
  echo "WARNING: no causal-conv1d (see /root/speedup.log); training at about half the speed."
fi
export PATH="/root/venv/bin:${PATH}"
export PYTORCH_CUDA_ALLOC_CONF="expandable_segments:True"  # fine-tune 4 warned of fragmented memory
unset HF_HOME  # the pod's own disk, as in serve.sh
pkill -f "vllm serve" || true  # the GPU is needed for training

{ echo "== packages"; /root/venv/bin/pip freeze; echo "== data"; md5sum data/*.jsonl; } > /root/versions.txt
SIZE=(--batch "${BATCH:-2}" --accumulate "${ACCUMULATE:-8}")  # 2 x 8 = 16 examples per update by default
if [ "${1:-}" = "check" ]; then
  python train.py --data data --out /root/ft-check --max-steps 5 "${SIZE[@]}" "${CONTINUE[@]}" 2>&1 | tee /root/train.log
else
  python train.py --data data --out "${OUT}" "${SIZE[@]}" "${EPOCHS[@]}" "${CONTINUE[@]}" 2>&1 | tee /root/train.log
  # Pack what must reach the laptop, with its md5, before anything else can go wrong.
  cp /root/train.log /root/versions.txt "${OUT}/"
  tar czf "/root/${RUN_NAME}-adapter.tgz" -C "${OUT}" adapter training.json train.log versions.txt
  (cd /root && md5sum "${RUN_NAME}-adapter.tgz" | tee "${RUN_NAME}-adapter.tgz.md5")
  echo "DOWNLOAD NOW, then compare the md5 on the laptop before stopping the pod: /root/${RUN_NAME}-adapter.tgz"
fi
