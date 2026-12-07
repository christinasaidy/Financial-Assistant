"""The pod scripts keep the pre-flight protections of 2026-11-24 (nothing here runs on a pod)."""

from pathlib import Path

DEPLOY = Path(__file__).resolve().parents[2] / "deploy" / "finetune"
FINETUNE = (DEPLOY / "finetune.sh").read_text(encoding="utf-8")
SERVE = (DEPLOY / "merge_and_serve.sh").read_text(encoding="utf-8")
SPEEDUP = (DEPLOY / "speedup.sh").read_text(encoding="utf-8")
FETCH = (DEPLOY / "fetch_checkpoint.sh").read_text(encoding="utf-8")


def test_training_cannot_change_vllm_s_packages_and_pins_peft():
    for script in (FINETUNE, SERVE):
        assert 'PEFT_VERSION="0.21.3"' in script
        assert '-c /root/constraints.txt "peft==${PEFT_VERSION}" accelerate' in script
        assert 'grep -viE "^(peft|accelerate)=="' in script  # a second run on the same pod can still pin peft


def test_the_speed_up_is_tried_with_a_time_limit_and_training_goes_on_without_it():
    assert "if ! timeout 1500 bash speedup.sh; then" in FINETUNE
    for piece in ("nvidia-cuda-nvcc==13.0.88", "nvidia-cuda-runtime==13.0.96", "nvidia-nvvm==13.0.88",
                  "nvidia-cuda-crt==13.0.88", "nvidia-cuda-cccl==13.0.85", "causal-conv1d==1.7.0",
                  "TORCH_CUDA_ARCH_LIST=9.0", "LIBRARY_PATH=$H/lib", "causal_conv1d_fn(x, w)"):  # fmt: skip
        assert piece in SPEEDUP, piece


def test_the_default_batch_fits_and_memory_fragmentation_is_avoided():
    assert '--batch "${BATCH:-2}" --accumulate "${ACCUMULATE:-8}"' in FINETUNE
    assert 'PYTORCH_CUDA_ALLOC_CONF="expandable_segments:True"' in FINETUNE
    assert "BATCH=8 ACCUMULATE=2 bash" not in FINETUNE  # the old advice, which runs out of memory on fine-tune 5


def test_the_real_run_packs_the_adapter_with_its_md5():
    assert 'tar czf "/root/${RUN_NAME}-adapter.tgz" -C "${OUT}" adapter training.json train.log versions.txt' in FINETUNE
    assert 'md5sum "${RUN_NAME}-adapter.tgz"' in FINETUNE


def test_serving_needs_the_adapter_and_name_and_never_falls_back_to_fine_tune_4():
    assert 'ADAPTER="${ADAPTER:?' in SERVE and 'MODEL_NAME="${MODEL_NAME:?' in SERVE
    assert "ft-4b" not in SERVE
    assert '--served-model-name "${MODEL_NAME}"' in SERVE
    assert '"$(cat "${MERGED}/adapter.md5" 2>/dev/null)" != "${SERVED_MD5}"' in SERVE  # re-merge another adapter


def test_the_checkpoint_copy_checks_its_md5_and_stays_outside_the_repo():
    assert 'DEST="${HOME}/Desktop/fyp_models/checkpoints/${RUN_NAME}"' in FETCH
    assert "MD5 MISMATCH" in FETCH and "sort -V" in FETCH


def test_every_pod_script_has_unix_line_endings():  # a Windows \r breaks bash on the pod ("$'\r': command not found")
    for script in DEPLOY.glob("*.sh"):
        assert b"\r" not in script.read_bytes(), script.name


def test_the_trial_trains_on_a_random_15_percent_under_its_own_name_and_is_packed_too():
    assert 'if [ "${1:-}" = "trial" ]; then\n  RUN_NAME="${RUN_NAME}-trial"\n  EPOCHS=(--epochs 0.15)' in FINETUNE
    assert '"${SIZE[@]}" "${EPOCHS[@]}" "${CONTINUE[@]}" 2>&1 | tee /root/train.log' in FINETUNE  # packed like the real run
    assert "--max-steps 5" in FINETUNE.split('if [ "${1:-}" = "check" ]')[1].split("else")[0]  # check stays 5 steps


def test_training_reads_the_last_epoch_s_validation_instead_of_running_it_again():
    script = (DEPLOY.parents[1] / "research" / "finetune" / "train.py").read_text(encoding="utf-8")
    assert "trainer.evaluate()" not in script  # a second identical pass cost 8 minutes in the trial
    assert 'eval_strategy="epoch"' in script and 'if "eval_loss" in entry' in script


def test_a_continuation_run_unpacks_the_adapter_and_pins_the_base_commit():  # ft6 -> ft7 (2026-12-02)
    assert 'BASE_REVISION="${BASE_REVISION:-851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a}"' in FINETUNE
    assert 'tar xzf "${FROM_ADAPTER}" -C /root/from-adapter' in FINETUNE
    assert "CONTINUE+=(--from-adapter /root/from-adapter/adapter)" in FINETUNE
    assert '--max-steps 5 "${SIZE[@]}" "${CONTINUE[@]}"' in FINETUNE  # the check run continues the same adapter
