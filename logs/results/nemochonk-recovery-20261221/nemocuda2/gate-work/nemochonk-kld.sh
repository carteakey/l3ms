#!/usr/bin/env bash
# nemochonk-kld.sh [--dry-run] [CHUNKS] - the mandatory quality gate for NemoChonk Nano (MXFP4_MOE).
#
# Candidate: Strata native from the authoritative tree (vendor/strata-nemochonk-ab/src-v3, binary
# build-v3/strata-nemochonk), driven teacher-forced through its opt-in scorer
# (`--score-tokens/--score-out`, integrated there; the standalone version was written as
# wave-2 nemollama.patch against nc_main.cpp). Default arm = the OMNI-V4 champion recipe
# (sweep/arms-v4-champ.txt header env + v4_10c_cg args), raw-mmap experts, so no spill scratch is needed.
# Reference: llama.cpp f16 K/V on the same GGUF
# (vendor/llama.cpp-master-next @ e5d71b589, the first master that loads `arch = nemochonk`), scored by
# `llama-perplexity --kl-divergence-base`, which also writes the token ids and each scored position's
# reference log-softmax. The reference is rerun against its own base to measure the noise floor.
#
# Identical token ids on both sides: the reference's corpus is tokenized by llama.cpp with the model's
# own Tekken tokenizer and the ids are read back out of the base file, so the corpus text is
# tokenizer-independent and the Qwen4 corpus is reused as-is (logs/results/qwen4-kld-20261209/corpus.txt).
#
# What the candidate can and cannot prove: with GATE_KLD=1 (default) and an engine binary carrying the
# --score-logits patch (nemocuda-logits-v2.patch), the candidate emits full-vocab fp32 logits per scored
# position and compare --follow --strict produces a true KLD/top-1/PPL row (metric "llama-perplexity
# --kl-divergence"). With GATE_KLD=0 or an engine binary without --score-logits, the gate falls back to
# top-1 agreement only (metric "top1-only (window hashes)", the same shape the Qwen4 gate uses), NOT on
# KLD. Mean KLD is always produced for the reference and the floor. A candidate-KLD pass requires
# GATE_KLD=1 and the patched engine binary; do not report one from a top-1-only row.
#
# Rows: $D/kld.jsonl, read by src/quality_results.rs (profile/date/top1_agree/floor/reference).
# Usage:
#   bash bench-models/nemochonk-kld.sh --dry-run          # print every command, touch nothing
#   bash bench-models/nemochonk-kld.sh 8                  # full gate: 8 chunks, 4,088 scored positions
#   CHUNKS=2 bash bench-models/nemochonk-kld.sh           # quick pass (~1/4 of the scored positions)
#   LABEL=evict0 bash bench-models/nemochonk-kld.sh 2     # one arm; results go to ...-<date>-evict0
#
# The gate is only meaningful next to its own control, so the OMNI-V4 default must be run as a ladder of
# one-switch-off arms. Each arm is one invocation with the *whole* CAND_ENV/CAND_ARGS replaced (they are
# word-split, so a placeholder like "..." would itself become an argv element: spell the base out instead),
# and LABEL names the run directory:
#
#   BASE_ENV='NC_RAW_MMAP_EXPERTS=1 NC_GPU_RAW_CONVERT=1 NC_VRAM_TRIM=1 NC_DEVICE_ROUTE=1 NC_EVICT_DENSE_CACHE=1'
#   BASE_ARGS='--ctx 2048 --vram-reserve-gb 0.375 --cpu-threads 10 --cuda-graph 1
#              --expert-profile logs/results/nemochonk-20261218/nemochonk-calibrated.eprof --promote 3'
#
#   arm        invocation beyond CHUNKS
#   control    (none: this script's default)                                    -> ...-<date>
#   raw0       CAND_ENV="$BASE_ENV NC_RAW_MMAP_EXPERTS=0"                        -> ...-<date>-raw0
#              (the shipped-bundle counterpart of the raw-mmap switch: the other four stay on, the converted
#               arenas take over and need the ~40 GiB spill dir. The effective-value parse of need_spill means
#               appending =0 to the bundle is enough; there is no separate spill flag to remember)
#   evict0     CAND_ENV="$BASE_ENV NC_EVICT_DENSE_CACHE=0"                      -> ...-<date>-evict0
#              (advices clean pages only, no arithmetic: expect a difference indistinguishable from noise, and
#               investigate anything beyond it)
#   devroute0  CAND_ENV="$BASE_ENV NC_DEVICE_ROUTE=0"                           -> ...-<date>-devroute0
#   rawconv0   CAND_ENV="$BASE_ENV NC_GPU_RAW_CONVERT=0"                        -> ...-<date>-rawconv0
#   trim0      CAND_ENV="$BASE_ENV NC_VRAM_TRIM=0"                              -> ...-<date>-trim0
#              (slot budget: movement here is expert-placement sensitivity, not precision loss)
#   graphs0    CAND_ARGS="$BASE_ARGS" minus '--cuda-graph 1'                     -> ...-<date>-graphs0
#   eprof0     CAND_ARGS="$BASE_ARGS" minus '--expert-profile <path>'            -> ...-<date>-eprof0
#   bare       CAND_ENV=-1                                                      -> ...-<date>-bare
#              (drops the whole env block: every engine default, no switches. This is a standalone control,
#               NOT a one-switch arm - it differs from control in five places at once and attributes nothing)
#
# Ladder rules (arm A builds, the rest inherit):
#   - run the control first; its D holds the noise floor every later arm reuses;
#   - later arms pass REUSE_FLOOR=<control D> so they copy that floor instead of paying a second full reference
#     pass. Reuse is refused unless the control's harness.txt exists and shows the same chunks/n_ctx AND the same
#     model/corpus/reference binary (FORCE_FLOOR_REUSE=1 overrides), because a floor from another shape or
#     another reference is not this arm's floor;
#   - the shared $BASE carries a .meta keyed on chunks/n_ctx/model size/corpus hash/reference binary, so a later
#     arm reuses it (and keeps the reference log in $W, copying it into its own D) or rebuilds it, never mixes;
#   - the profile needs a private copy per arm, not per ladder run: NcEngine::unload() flushes the hit histogram
#     to NC_EPROF_SAVE or, when that is unset, to the --expert-profile path itself (nc_engine.cu:3679 -> :3642),
#     so an arm that sets nothing still re-calibrates the profile it scored with and the next arm starts from
#     moved bytes. This script copies the profile into its own D and scores that copy (EPROF_INPLACE=1 opts out),
#     which is why one ladder-level snapshot is a safe frozen *source* but never a shared *scored* file;
#   - pass PAIRED_WITH=<control D> on the later arms to get discordant_b/discordant_c merged into the row, so
#     the README can print a paired McNemar verdict instead of the unpaired fallback;
#   - CHUNKS=2 screens, CHUNKS=8 confirms, and the two shapes need their own reference base.
#
# The ablation arms put the same key twice ("$BASE_ENV NC_DEVICE_ROUTE=0"): `env` collapses the duplicates before
# exec, so the child's getenv sees the last value and the arm really is the control minus one switch (verified by
# probing a child under `env A=1 A=0`). Without that, every arm below would silently be a second control.
#
# Read them as top-1 agreement against the same reference and floor: an arm that loses top-1 outside the
# binomial noise band (see README.md, which computes SE from the row's observed agreement) is the one whose
# switch is not free, no matter what it does to t/s. Do not require literal identity from evict0 or raw0 - cache
# state, promotion timing and fp32 accumulation order can move near-ties - compare against a same-config repeat
# floor instead.
#
# MTP is not a quality arm here: the scorer calls forward_tokens directly and never runs the speculative step
# (vendor/strata-nemochonk-ab/src-v3/engine/src/nemochonk/nc_main.cpp:825,835 vs step_mtp_greedy at :477,925,1076),
# so attaching the head tests loading and placement only, never draft acceptance or rollback. Spell it
# `--mtp 1 --mtp-gguf <file>` (:141,:143; `--mtp` itself is the 0|1 switch, :625).
set -euo pipefail
REPO="$(cd -- "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$REPO/bench-models/bench-env.sh"

DRY=0
POS=()
for a in "$@"; do
  case "$a" in
    --dry-run|-n) DRY=1 ;;
    -h|--help) awk 'NR > 1 && /^set -euo pipefail/{exit} NR > 1' "${BASH_SOURCE[0]}"; exit 0 ;;
    *) POS+=("$a") ;;
  esac
done
CHUNKS="${POS[0]:-${CHUNKS:-8}}"
N_CTX="${N_CTX:-1024}"
# GATE_KLD=1 (default): candidate emits --score-logits and compare uses --follow --strict for a true
# KLD/top-1/PPL row. GATE_KLD=0: legacy top-1-only path (--score-out + compare --hashes).
GATE_KLD="${GATE_KLD:-1}"

# ---- inputs --------------------------------------------------------------------------------------
MODEL="${NEMO_MODEL:-<MEDIA_ROOT>/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf}"
CORPUS="${CORPUS:-$REPO/logs/results/qwen4-kld-20261209/corpus.txt}"
REF_BIN="${REF_BIN:-$REPO/vendor/llama.cpp-master-next/build/bin/llama-perplexity}"
# Authority: vendor/strata-nemochonk-ab/src-v3 + build-v3 (nemostrata's CMake receipt), not the wave-1
# candidate tree. build-v3/strata-nemochonk carries the --score-tokens/--score-out patch.
CAND_SRC="${CAND_SRC:-$REPO/vendor/strata-nemochonk-ab/src-v3}"
CAND_BIN="${CAND_BIN:-$REPO/vendor/strata-nemochonk-ab/build-v3/strata-nemochonk}"
W="${W:-<DEV_ROOT>/kld-tmp/nemochonk}"                  # scratch: base file + per-chunk token ids
LABEL="${LABEL:-}"
D="${D:-$REPO/logs/results/nemochonk-kld-$(date +%Y%m%d)${LABEL:+-$LABEL}}"
PY="${PY:-$REPO/.venv-comfy/bin/python}"
BASE="$W/ref-nemo-f16.kld"
TOKDIR="$W/tok"
FLOOR_LOG="$D/ref-rerun-floor.log"
REF_LOG="$D/ref-llama-f16.log"
# The noise floor is arm-independent (a rerun of the reference against its own base), so a ladder builds it once in
# the control arm and every later arm reuses it with REUSE_FLOOR=<control D> instead of paying a second full
# reference pass. The reused log is copied into the arm's own directory, so each D stays self-contained, and it is
# only accepted when the control's harness.txt says it was built at the same shape (a 2-chunk floor silently
# borrowed by an 8-chunk arm would make the whole report lie).
# NemoChonk's model is 31 GB: hashing it costs minutes, but a size alone would accept a re-quantised or
# re-downloaded file at the same path with the same length. First and last MiB plus the size is the same pattern
# the corpus and the reference binary already follow, at a cost the pre-flight can pay.
model_ident() { # model_ident <path>
  local f="$1" b h t
  b=$(stat -c %s "$f" 2>/dev/null || echo unknown)
  h=$(head -c 1048576 "$f" 2>/dev/null | sha256sum | cut -c1-16)
  t=$(tail -c 1048576 "$f" 2>/dev/null | sha256sum | cut -c1-16)
  printf 'bytes=%s head16=%s tail16=%s' "$b" "$h" "$t"
}

REUSE_FLOOR="${REUSE_FLOOR:-}"
FLOOR_REUSED=0
if [ -n "$REUSE_FLOOR" ]; then
  if [ ! -f "$REUSE_FLOOR/ref-rerun-floor.log" ]; then
    echo "REUSE_FLOOR=$REUSE_FLOOR has no ref-rerun-floor.log: run the control arm there first" >&2; exit 2
  fi
  # Provenance is mandatory: a floor directory without harness.txt cannot say what shape or what inputs produced
  # its number, so it is refused rather than defaulted to "looks fine". Both fields must parse.
  if [ ! -f "$REUSE_FLOOR/harness.txt" ]; then
    echo "REUSE_FLOOR=$REUSE_FLOOR has no harness.txt: cannot verify the floor's shape or inputs, refusing" >&2; exit 2
  fi
  ctl_chunks=$(sed -n 's/^chunks: \([0-9]*\) .*/\1/p' "$REUSE_FLOOR/harness.txt")
  ctl_nctx=$(sed -n 's/^chunks: [0-9]* n_ctx: \([0-9]*\).*/\1/p' "$REUSE_FLOOR/harness.txt")
  ctl_model=$(sed -n 's/^model: \(.*\) bytes=.*/\1/p' "$REUSE_FLOOR/harness.txt")
  ctl_model_bytes=$(sed -n 's/^model: .* bytes=\([0-9]*\) .*/\1/p' "$REUSE_FLOOR/harness.txt")
  ctl_model_head=$(sed -n 's/^model: .* head16=\([0-9a-f]*\) .*/\1/p' "$REUSE_FLOOR/harness.txt")
  ctl_model_tail=$(sed -n 's/^model: .* tail16=\([0-9a-f]*\)$/\1/p' "$REUSE_FLOOR/harness.txt")
  ctl_corpus=$(sed -n 's/^corpus: \(.*\) sha256_16 .*/\1/p' "$REUSE_FLOOR/harness.txt")
  ctl_corpus_sha=$(sed -n 's/^corpus: .* sha256_16 \([0-9a-f]*\)$/\1/p' "$REUSE_FLOOR/harness.txt")
  ctl_ref=$(sed -n 's/^reference_bin: \(.*\) sha256_16 .*/\1/p' "$REUSE_FLOOR/harness.txt")
  ctl_ref_sha=$(sed -n 's/^reference_bin: .* sha256_16 \([0-9a-f]*\)$/\1/p' "$REUSE_FLOOR/harness.txt")
  # Identity means the CONTENT of the inputs, not the paths: a corpus or model edited in place keeps its path and
  # changes its bytes, and comparing only paths (as this did) let an arm inherit a floor computed from other
  # data while its own harness.txt recorded the new data - a row that cannot be reproduced from either file.
  _mi="$(model_ident "$MODEL")"
  cur_model_bytes="${_mi#bytes=}"; cur_model_bytes="${cur_model_bytes%% *}"
  cur_model_head="${_mi#*head16=}"; cur_model_head="${cur_model_head%% *}"
  cur_model_tail="${_mi##*tail16=}"
  cur_corpus_sha=$(sha256sum "$CORPUS" 2>/dev/null | cut -c1-16)
  cur_ref_sha=$(sha256sum "$REF_BIN" 2>/dev/null | cut -c1-16)
  bad=""
  [ -n "$ctl_chunks" ] || bad="chunks"
  [ -n "$ctl_nctx" ] || bad="${bad:-n_ctx}"
  [ -n "$ctl_model" ] || bad="${bad:-model}"
  [ -n "$ctl_corpus" ] || bad="${bad:-corpus}"
  [ -n "$ctl_ref" ] || bad="${bad:-reference_bin}"
  [ -n "$ctl_model_bytes" ] || bad="${bad:-model-bytes}"
  [ -n "$ctl_model_head" ] || bad="${bad:-model-head16}"
  [ -n "$ctl_model_tail" ] || bad="${bad:-model-tail16}"
  [ -n "$ctl_corpus_sha" ] || bad="${bad:-corpus-sha}"
  [ -n "$ctl_ref_sha" ] || bad="${bad:-reference-sha}"
  if [ -n "$bad" ]; then
    if [ "${FORCE_FLOOR_REUSE:-0}" != 1 ]; then
      echo "REUSE_FLOOR=$REUSE_FLOOR harness.txt is missing/unparsable '$bad': refusing (FORCE_FLOOR_REUSE=1 overrides)" >&2
      exit 2
    fi
  elif [ "$ctl_chunks" != "$CHUNKS" ] || [ "$ctl_nctx" != "$N_CTX" ] \
    || [ "$ctl_model" != "$MODEL" ] || [ "$ctl_model_bytes" != "$cur_model_bytes" ] \
    || [ "$ctl_model_head" != "$cur_model_head" ] || [ "$ctl_model_tail" != "$cur_model_tail" ] \
    || [ "$ctl_corpus" != "$CORPUS" ] || [ "$ctl_corpus_sha" != "$cur_corpus_sha" ] \
    || [ "$ctl_ref" != "$REF_BIN" ] || [ "$ctl_ref_sha" != "$cur_ref_sha" ]; then
    if [ "${FORCE_FLOOR_REUSE:-0}" != 1 ]; then
      echo "REUSE_FLOOR=$REUSE_FLOOR does not match this arm's inputs: refusing (FORCE_FLOOR_REUSE=1 overrides)" >&2
      echo "  floor : chunks=$ctl_chunks n_ctx=$ctl_nctx model=$(basename "$ctl_model") bytes=$ctl_model_bytes" \
           "head16=$ctl_model_head tail16=$ctl_model_tail" \
           "corpus=$(basename "$ctl_corpus") sha256_16=$ctl_corpus_sha" \
           "ref=$(basename "$ctl_ref") sha256_16=$ctl_ref_sha" >&2
      echo "  this  : chunks=$CHUNKS n_ctx=$N_CTX model=$(basename "$MODEL") bytes=$cur_model_bytes" \
           "head16=$cur_model_head tail16=$cur_model_tail" \
           "corpus=$(basename "$CORPUS") sha256_16=$cur_corpus_sha" \
           "ref=$(basename "$REF_BIN") sha256_16=$cur_ref_sha" >&2
      exit 2
    fi
  fi
  FLOOR_REUSED=1
  FLOOR_LOG="$D/ref-rerun-floor.reused-from-$(basename "$REUSE_FLOOR").log"
fi
# Strata candidate: the OMNI-V4 championship recipe (sweep/arms-v4-champ.txt header env + the champion
# v4_10c_cg args), plus the 2,048-token context this gate scores in.
EPROF="$REPO/logs/results/nemochonk-20261218/nemochonk-calibrated.eprof"
# Word-split into arrays: a quoted default would become ONE argv element and the engine would see a single
# giant flag. Paths with spaces are therefore not supported here (none of ours have one).
read -r -a CAND_ARGS <<<"${CAND_ARGS:---ctx 2048 --vram-reserve-gb 0.375 --cpu-threads 10 --cuda-graph 1 --expert-profile $EPROF --promote 3}"
read -r -a CAND_ENV <<<"${CAND_ENV:-NC_RAW_MMAP_EXPERTS=1 NC_GPU_RAW_CONVERT=1 NC_VRAM_TRIM=1 NC_DEVICE_ROUTE=1 NC_EVICT_DENSE_CACHE=1}"
# A documented arm that means "drop the whole env block" passes CAND_ENV=-1. Strip that sentinel here so it can
# never become an argument to `env` (`env -1 <bin>` fails as an invalid option).
CAND_ENV_KEEP=()
for _v in "${CAND_ENV[@]}"; do
  case "$_v" in -1|none) ;; *) CAND_ENV_KEEP+=("$_v") ;; esac
done
CAND_ENV=("${CAND_ENV_KEEP[@]}")
# The spill scratch belongs to the *converted* expert arenas only: with raw-mmap experts the experts are read
# straight from the mmap and nothing is repacked, so no 35-40 GiB allocation happens. Read the *effective* value
# of the switch, not the presence of any `NC_RAW_MMAP_EXPERTS=1`: `env` applies these left to right, so a later
# =0 wins, and an arm that appends `NC_RAW_MMAP_EXPERTS=0` to the default bundle really does take the converted
# path. Absent from CAND_ENV means "whatever the engine defaults to", which is unknown here, so assume the spill.
raw_mmap_effective=unset
for _v in "${CAND_ENV[@]}"; do
  case "$_v" in
    NC_RAW_MMAP_EXPERTS=*) raw_mmap_effective="${_v#NC_RAW_MMAP_EXPERTS=}" ;;
  esac
done
need_spill=0
if [ "${FORCE_SPILL:-0}" = 1 ]; then
  need_spill=1
elif [ "$raw_mmap_effective" != 1 ]; then
  need_spill=1
fi
if [ "$need_spill" = 1 ]; then export NC_SPILL_DIR="${NC_SPILL_DIR:-<MEDIA_ROOT>/nemo-spill}"; fi
# One launch prefix, always built as an array starting with `env`. The previous version expanded an empty env
# prefix followed by "${spill_env[@]}", and a bare `NC_SPILL_DIR=... <bin>` from an array is not an assignment:
# bash tried to *execute* "NC_SPILL_DIR=..." and the conv arm died with 127 at launch while the dry-run line
# looked correct. Assignment words only bind when they are literal text in the command, so route them through env.
LAUNCH_PREFIX=(env "${CAND_ENV[@]}")
if [ "$need_spill" = 1 ]; then LAUNCH_PREFIX+=("NC_SPILL_DIR=${NC_SPILL_DIR:-}"); fi

REF_CMD=("$REF_BIN" -m "$MODEL" -f "$CORPUS" -c "$N_CTX" -b "$N_CTX" --chunks "$CHUNKS"
         -ngl 99 --cpu-moe -fa on --threads 10)
# f16 K/V is llama.cpp's default: do NOT pass -ctk/-ctv, --mlock or --no-mmap (AGENTS.md bench hygiene,
# mmap keeps the 53 GiB of experts file-backed instead of resident).
WRITE_CMD=("${REF_CMD[@]}" --kl-divergence-base "$BASE")
FLOOR_CMD=("${REF_CMD[@]}" --kl-divergence --kl-divergence-base "$BASE")

say() { printf '%s\n' "$*"; }
run() { # run <log> <cmd...>
  local log="$1"; shift
  if [ "$DRY" = 1 ]; then say "  $* > $log 2>&1"; return 0; fi
  mkdir -p "$(dirname "$log")"
  "$@" >"$log" 2>&1 || { say "FAILED (see $log)"; tail -20 "$log"; return 1; }
}
parse() { # parse <log> <label-regex> -> first captured float after the label
  sed -n "s/.*$2:[[:space:]]*\([-0-9.]*\).*/\1/p" "$1" | tail -1
}

say "== NemoChonk quality gate: candidate (Strata native) vs reference (llama.cpp f16) =="
say "model     : $MODEL"
say "corpus    : $CORPUS ($( [ -f "$CORPUS" ] && wc -m <"$CORPUS" || echo '?') chars, CHUNKS=$CHUNKS x $N_CTX)"
say "reference : $REF_BIN"
say "candidate : $CAND_BIN ${CAND_ARGS[*]}"
say "cand env  : $(if [ "${#CAND_ENV[@]}" -gt 0 ]; then printf '%s' "${CAND_ENV[*]}"; else printf 'none (engine launched bare)'; fi)"
say "cand src  : $CAND_SRC"
say "scratch   : $W   results: $D"
say "spill     : $(if [ "$need_spill" = 1 ]; then printf 'required, %s (converted-arena path)' "${NC_SPILL_DIR:-}"; else printf 'none (raw-mmap experts)'; fi)"
if [ "$DRY" = 1 ]; then
  say ""
  say "-- 1. reference, writes the base (tokens + per-position reference log-softmax) --"
  if [ -f "$BASE" ]; then say "  (skip: $BASE exists, RM_BASE=1 to force)"; else
    say "  ${WRITE_CMD[*]} > $REF_LOG 2>&1"; fi
  say "-- 2. pull the exact token ids the reference scored --"
  say "  $PY $REPO/bench-models/qwen4-strata-kld.py tokens $BASE $TOKDIR"
  if [ "$FLOOR_REUSED" = 1 ]; then
    say "-- 3. noise floor: reused from $REUSE_FLOOR (no reference rerun) --"
    say "  cp $REUSE_FLOOR/ref-rerun-floor.log $FLOOR_LOG"
  else
    say "-- 3. reference rerun against its own base = noise floor --"
    say "  ${FLOOR_CMD[*]} > $FLOOR_LOG 2>&1"
    say "  floor = Same top p / 100, floor KLD = Mean KLD"
  fi
  say "-- 4. candidate, teacher-forced on those ids, one process per chunk --"
  for c in $(seq 0 $((CHUNKS - 1))); do
    if [ "$GATE_KLD" = 1 ]; then
      say "  (cd $(dirname "$CAND_BIN") && ${LAUNCH_PREFIX[*]} $CAND_BIN --model $MODEL ${CAND_ARGS[*]} \\"
      say "     --score-tokens $TOKDIR/chunk$c.tok --score-out $D/strata-c$c.hashes \\"
      say "     --score-logits $D/strata-c$c.logits) > $D/strata-c$c.log 2>&1"
    else
      say "  (cd $(dirname "$CAND_BIN") && ${LAUNCH_PREFIX[*]} $CAND_BIN --model $MODEL ${CAND_ARGS[*]} \\"
      say "     --score-tokens $TOKDIR/chunk$c.tok --score-out $D/strata-c$c.hashes) > $D/strata-c$c.log 2>&1"
    fi
  done
  if [ "$GATE_KLD" = 1 ]; then
    say "-- 5. score: KLD + top-1 vs the reference (full-vocab logits, strict chunk/row validation) --"
    say "  $PY $REPO/bench-models/qwen4-strata-kld.py compare $BASE $D/strata-c*.logits --follow --strict \\"
    say "     --label strata-nemochonk --reference 'llama.cpp f16, same GGUF' --floor \$FLOOR --out $D/kld.jsonl"
  else
    say "-- 5. score: top-1 agreement vs the reference, plus reference/floor in the same row --"
    say "  $PY $REPO/bench-models/qwen4-strata-kld.py compare $BASE $D/strata-c*.hashes --hashes \\"
    say "     --label strata-nemochonk --reference 'llama.cpp f16, same GGUF' --floor \$FLOOR --out $D/kld.jsonl"
  fi
  say ""
  say "(no model was loaded; nothing was written)"
  exit 0
fi

for f in "$MODEL" "$CORPUS" "$CAND_BIN" "$PY"; do
  [ -e "$f" ] || { say "error: missing $f"; exit 1; }
done
if [ ! -x "$REF_BIN" ]; then
  say "error: $REF_BIN is not built. llama.cpp-master-next ships only llama-server here, so build the"
  say "       reference scorer first (CPU-only compile, no GPU use, -j3 as wave-2 allows):"
  say "       cmake --build vendor/llama.cpp-master-next/build -j3 --target llama-perplexity"
  exit 1
fi

# A full run pins tens of GiB: one heavy job at a time, and the router stopped for the duration.
require_heavy_slot || exit 1
require_router_down || exit 1
mkdir -p "$D" "$W" "$TOKDIR"

# Only the converted-arena path allocates the O_TMPFILE scratch: fail early there, and do not demand the disk
# at all when the experts are read raw from the mmap (the default).
if [ "$need_spill" = 1 ]; then
  mkdir -p "$NC_SPILL_DIR"
  FREE_GIB=$(df -BG --output=avail "$NC_SPILL_DIR" 2>/dev/null | tail -1 | tr -dc '0-9')
  [ "${FREE_GIB:-0}" -ge "${SPILL_GIB:-40}" ] || {
    say "error: $NC_SPILL_DIR has ${FREE_GIB:-?} GiB free, the converted-arena spill path needs ${SPILL_GIB:-40} GiB"
    say "       free about $(( ${SPILL_GIB:-40} - ${FREE_GIB:-0} )) GiB there, point NC_SPILL_DIR elsewhere, or"
    say "       keep NC_RAW_MMAP_EXPERTS=1 (the default: raw-mmap experts need no spill scratch)"
    exit 1
  }
fi

# ---- per-arm expert-profile isolation -------------------------------------------------------------
# NcEngine::unload() flushes the hit histogram unconditionally, to NC_EPROF_SAVE *or, when that is unset, to the
# --expert-profile path itself* (nc_engine.cu:3679 -> :3642, merge/decay at :3655). So an arm that sets nothing
# still re-calibrates the profile it scored with: five different contents in fifteen minutes on the shared file,
# same size throughout. Isolation therefore has to be per invocation, not per ladder run - one copy shared by
# several arms is rewritten by the first arm before the second scores with it.
# Each run copies the profile it was given into its own D and scores that copy; the write-back then lands on the
# copy, and the frozen original is never touched. EPROF_INPLACE=1 restores the old behaviour (one shared file).
EPROF_SRC=""
EPROF_SRC_SHA=""
if [ "$DRY" != 1 ] && [ "${EPROF_INPLACE:-0}" != 1 ]; then
  idx=-1
  for i in "${!CAND_ARGS[@]}"; do
    case "${CAND_ARGS[$i]}" in
      --expert-profile) idx=$((i + 1)) ;;
      --expert-profile=*) idx=$i ;;
    esac
  done
  if [ "$idx" -ge 0 ]; then
    case "${CAND_ARGS[$idx]}" in
      --expert-profile=*) src="${CAND_ARGS[$idx]#*=}" ;;
      *)                  src="${CAND_ARGS[$idx]}" ;;
    esac
    if [ -f "$src" ]; then
      mkdir -p "$D"
      EPROF_SRC="$src"
      EPROF_SRC_SHA="$(sha256sum "$src" | cut -c1-16)"
      cp "$src" "$D/eprof-scored.eprof"
      if [ "$(sha256sum "$D/eprof-scored.eprof" | cut -c1-16)" != "$EPROF_SRC_SHA" ]; then
        echo "error: profile copy into $D does not match the source; refusing to score with it" >&2; exit 1
      fi
      case "${CAND_ARGS[$idx]}" in
        --expert-profile=*) CAND_ARGS[$idx]="--expert-profile=$D/eprof-scored.eprof" ;;
        *)                  CAND_ARGS[$idx]="$D/eprof-scored.eprof" ;;
      esac
    fi
  fi
fi

# Harness provenance: the audit (msg-001 item 5) asks that a run directory record the exact
# scripts and binaries that produced it, not only the numbers.
{
  printf '# nemochonk-kld harness\ndate: %s\ngit_head: %s\ngit_dirty: %s\n' \
    "$(date -Is)" \
    "$(git -C "$REPO" rev-parse HEAD 2>/dev/null || echo unknown)" \
    "$(if [ -n "$(git -C "$REPO" status --porcelain 2>/dev/null)" ]; then echo yes; else echo no; fi)"
  for f in "$REPO/bench-models/nemochonk-kld.sh" "$REPO/bench-models/qwen4-strata-kld.py" \
           "$REF_BIN" "$CAND_BIN"; do
    [ -e "$f" ] && printf 'sha256_16 %s %s\n' "$(sha256sum "$f" | cut -c1-16)" "$(basename "$f")"
  done
  printf 'chunks: %s n_ctx: %s spill_required: %s\n' "$CHUNKS" "$N_CTX" "$need_spill"
  printf 'floor: %s\n' "$(if [ "$FLOOR_REUSED" = 1 ]; then printf 'reused from %s' "$REUSE_FLOOR"; else printf 'own reference rerun'; fi)"
  # The reference inputs, so REUSE_FLOOR can prove a borrowed floor came from the same model/corpus/reference
  # rather than only the same chunk count.
  printf 'model: %s %s\n' "$MODEL" "$(model_ident "$MODEL")"
  printf 'corpus: %s sha256_16 %s\n' "$CORPUS" "$(sha256sum "$CORPUS" 2>/dev/null | cut -c1-16)"
  printf 'reference_bin: %s sha256_16 %s\n' "$REF_BIN" "$(sha256sum "$REF_BIN" 2>/dev/null | cut -c1-16)"
  printf 'cand_args: %s\ncand_env: %s\ncandidate_src: %s\n' "${CAND_ARGS[*]}" \
    "$(if [ "${#CAND_ENV[@]}" -gt 0 ]; then printf '%s' "${CAND_ENV[*]}"; else printf 'none (engine launched bare)'; fi)" "$CAND_SRC"
  for f in "$CAND_SRC/engine/src/nemochonk/nc_engine.cu" "$CAND_SRC/engine/src/nemochonk/nc_main.cpp" \
           "$CAND_SRC/engine/src/nemochonk/nc_cpu_mxfp4_avx2.cpp"; do
    [ -e "$f" ] && printf 'src_sha256_16 %s %s\n' "$(sha256sum "$f" | cut -c1-16)" "$(basename "$f")"
  done
  for f in "$REPO"/logs/results/nemochonk-20261218/*.patch "$REPO"/logs/results/nemochonk-20261218/*/*.patch; do
    [ -e "$f" ] && printf 'patch_sha256_16 %s %s\n' "$(sha256sum "$f" | cut -c1-16)" "${f#"$REPO"/}"
  done
  printf 'score_flags_in_binary: %s\n' "$(strings "$CAND_BIN" 2>/dev/null | grep -c 'score-tokens\|score-out\|score-logits')"
  printf 'label: %s\n' "${LABEL:-default}"
  # Candidate source identity. Claim a revision only when CAND_SRC *is* a checkout root: `git -C` happily walks
  # up, so a plain copy of the sources inside this repo would otherwise report the l3ms HEAD as if it were the
  # engine's own revision. Today src-v3 has its own .git; if that ever disappears the fallback names the
  # containing repo instead of lying.
  cand_root="$(git -C "$CAND_SRC" rev-parse --show-toplevel 2>/dev/null || true)"
  cand_git=""
  if [ -n "$cand_root" ] && [ "$(cd "$cand_root" 2>/dev/null && pwd -P)" = "$(cd "$CAND_SRC" 2>/dev/null && pwd -P)" ]; then
    cand_git="$(git -C "$CAND_SRC" rev-parse HEAD 2>/dev/null || true)"
  fi
  if [ -n "$cand_git" ]; then
    printf 'candidate_git_head: %s\ncandidate_git_dirty: %s\ncandidate_git_dirty_files: %s\n' "$cand_git" \
      "$(if [ -n "$(git -C "$CAND_SRC" status --porcelain 2>/dev/null)" ]; then echo yes; else echo no; fi)" \
      "$(git -C "$CAND_SRC" status --porcelain 2>/dev/null | wc -l)"
    # The applied patch set IS this tree's dirty diff: src-v3 is an upstream commit plus the wave patches, and those
    # patches live outside this repo, so this hash is the only self-contained identity of the code that was scored.
    printf 'candidate_diff_sha256_16: %s\n' \
      "$(git -C "$CAND_SRC" diff 2>/dev/null | sha256sum | cut -c1-16)"
  else
    printf 'candidate_git_head: none (src-v3 is not its own git checkout; containing repo HEAD %s)\n' \
      "$(git -C "$REPO" rev-parse HEAD 2>/dev/null || echo unknown)"
  fi
  eprof_path=""
  for i in "${!CAND_ARGS[@]}"; do
    # Both spellings, because an arm that passes --expert-profile=<path> would otherwise record "none" while
    # happily scoring with a profile.
    case "${CAND_ARGS[$i]}" in
      --expert-profile) eprof_path="${CAND_ARGS[$((i + 1))]:-}" ;;
      --expert-profile=*) eprof_path="${CAND_ARGS[$i]#*=}" ;;
    esac
  done
  if [ -n "$eprof_path" ] && [ -e "$eprof_path" ]; then
    printf 'expert_profile %s sha256_16 %s\n' "$(basename "$eprof_path")" \
      "$(sha256sum "$eprof_path" | cut -c1-16)"
    if [ -n "$EPROF_SRC" ]; then
      printf 'expert_profile_isolation: private copy scored; write-back stays in this run directory\n'
      printf 'expert_profile_source: %s sha256_16 %s\n' "$(basename "$EPROF_SRC")" "$EPROF_SRC_SHA"
    else
      printf 'expert_profile_isolation: NONE (shared file; the engine rewrites it on unload, nc_engine.cu:3642)\n'
    fi
  else
    printf 'expert_profile: %s\n' "${eprof_path:-none}"
  fi
} > "$D/harness.txt"

# ---- 1. reference ------------------------------------------------------------------------------
# The base is shared scratch ($W) but each arm writes its own D, so the base and its log have to be reusable as
# one unit: keeping the canonical reference log next to the base (and copying it into this arm's D) is what stops
# a later arm from seeing an existing base and then dying on a missing $D/ref-llama-f16.log. The base is also
# keyed on shape and inputs (chunks, n_ctx, model size, corpus hash, reference binary), so a chunks=2 screening
# base can never be silently reused by a chunks=8 confirmation arm.
BASE_META="$BASE.meta"
REF_LOG_CANON="$W/ref-llama-f16.log"
want_base_id="chunks=$CHUNKS n_ctx=$N_CTX model=$MODEL $(model_ident "$MODEL") corpus=$CORPUS sha256_16=$(sha256sum "$CORPUS" 2>/dev/null | cut -c1-16) reference_bin=$REF_BIN sha256_16=$(sha256sum "$REF_BIN" 2>/dev/null | cut -c1-16)"
have_base_id="$(cat "$BASE_META" 2>/dev/null || true)"
BASE_REUSED=0
if [ -f "$BASE" ] && [ "${RM_BASE:-0}" != 1 ] && [ "$have_base_id" = "$want_base_id" ] && [ -f "$REF_LOG_CANON" ]; then
  BASE_REUSED=1
  say "[1/5] reference base matches this shape and inputs: $BASE"
  mkdir -p "$D"; cp "$REF_LOG_CANON" "$REF_LOG"
else
  if [ -f "$BASE" ] && [ "${RM_BASE:-0}" != 1 ] && [ "$have_base_id" != "$want_base_id" ]; then
    say "[1/5] reference base is for another shape/input set, rebuilding: $BASE"
    say "      want: $want_base_id"
    say "      have: ${have_base_id:-<no .meta, provenance unknown>}"
  else
    say "[1/5] reference: llama.cpp f16 K/V, --cpu-moe, writes $BASE"
  fi
  rm -rf "$TOKDIR"
  run "$REF_LOG_CANON" "${WRITE_CMD[@]}" || exit 1
  mkdir -p "$D"; cp "$REF_LOG_CANON" "$REF_LOG"
  printf '%s\n' "$want_base_id" >"$BASE_META"
fi
grep -q "calculating perplexity over ${CHUNKS} chunks" "$REF_LOG" || {
  say "error: the reference did not score $CHUNKS chunks (corpus too short?). See $REF_LOG"; exit 1; }

# ---- 2. token ids ------------------------------------------------------------------------------
if [ -f "$TOKDIR/chunk0.tok" ] && [ "$BASE_REUSED" = 1 ]; then
  say "[2/5] token ids already extracted for this base: $TOKDIR"
else
  say "[2/5] extracting the reference's token ids"
  # A rebuilt base rm -rf's $TOKDIR above, and the tokens extractor writes chunk*.tok into it without
  # creating it, so a first run at a new shape (or any rebuild) used to die here with FileNotFoundError.
  mkdir -p "$TOKDIR"
  "$PY" "$REPO/bench-models/qwen4-strata-kld.py" tokens "$BASE" "$TOKDIR" | tee "$D/tokens.txt"
  # Per-chunk token-id digests, so a later run at another shape can prove that chunks 0..k are the
  # same ids (and therefore that two rows are pairable) without keeping the id files around. The
  # row-level tokens_sha256_16 covers the whole set, so it always differs across shapes.
  for t in "$TOKDIR"/chunk*.tok; do
    [ -f "$t" ] || continue
    printf 'chunk %s sha256_16 %s count %s\n' \
      "$(basename "$t" .tok | sed 's/^chunk//')" \
      "$(sha256sum "$t" | cut -c1-16)" \
      "$(tr -cd ',' < "$t" | wc -c)" >>"$D/tokens.txt"
  done
fi

# ---- 3. noise floor ----------------------------------------------------------------------------
if [ "$FLOOR_REUSED" = 1 ]; then
  say "[3/5] noise floor reused from $REUSE_FLOOR (same shape, no reference rerun)"
  cp "$REUSE_FLOOR/ref-rerun-floor.log" "$FLOOR_LOG"
else
  say "[3/5] reference rerun against its own base (noise floor)"
  run "$FLOOR_LOG" "${FLOOR_CMD[@]}"
fi
FLOOR_PCT=$(parse "$FLOOR_LOG" "Same top p")
FLOOR_KLD=$(parse "$FLOOR_LOG" "Mean    KLD")
FLOOR=$(python3 -c "print(f'{${FLOOR_PCT:-0}/100:.6f}')")
say "      floor: top-1 ${FLOOR_PCT:-?}%  KLD ${FLOOR_KLD:-?}"

# ---- 4. candidate ------------------------------------------------------------------------------
DUMPS=()
for c in $(seq 0 $((CHUNKS - 1))); do
  if [ "$GATE_KLD" = 1 ]; then
    out="$D/strata-c$c.logits"
    hash_out="$D/strata-c$c.hashes"
    say "[4/5] candidate chunk $c -> $out (+ $hash_out)"
    ( cd "$(dirname "$CAND_BIN")" && "${LAUNCH_PREFIX[@]}" "$CAND_BIN" --model "$MODEL" \
        "${CAND_ARGS[@]}" --score-tokens "$TOKDIR/chunk$c.tok" --score-out "$hash_out" \
        --score-logits "$out" ) \
        >"$D/strata-c$c.log" 2>&1 || { say "chunk $c failed (see $D/strata-c$c.log)"; tail -20 "$D/strata-c$c.log"; exit 1; }
  else
    out="$D/strata-c$c.hashes"
    say "[4/5] candidate chunk $c -> $out"
    ( cd "$(dirname "$CAND_BIN")" && "${LAUNCH_PREFIX[@]}" "$CAND_BIN" --model "$MODEL" \
        "${CAND_ARGS[@]}" --score-tokens "$TOKDIR/chunk$c.tok" --score-out "$out" ) \
        >"$D/strata-c$c.log" 2>&1 || { say "chunk $c failed (see $D/strata-c$c.log)"; tail -20 "$D/strata-c$c.log"; exit 1; }
  fi
  DUMPS+=("$out")
done

# ---- 5. score ----------------------------------------------------------------------------------
say "[5/5] scoring against the reference"
EXTRA=()
ENGINE_BUILD="$(bench_engine_build "$CAND_BIN" 2>/dev/null || true)"
[ -n "$ENGINE_BUILD" ] && EXTRA+=(--engine-build "$ENGINE_BUILD")
if [ "$GATE_KLD" = 1 ]; then
  "$PY" "$REPO/bench-models/qwen4-strata-kld.py" compare "$BASE" "${DUMPS[@]}" --follow --strict \
    --label "${LABEL:-strata-nemochonk}" --reference "llama.cpp f16, same GGUF" --floor "$FLOOR" \
    ${PROFILE:+--profile "$PROFILE"} --out "$D/kld.jsonl" "${EXTRA[@]}"
else
  "$PY" "$REPO/bench-models/qwen4-strata-kld.py" compare "$BASE" "${DUMPS[@]}" --hashes \
    --label "${LABEL:-strata-nemochonk}" --reference "llama.cpp f16, same GGUF" --floor "$FLOOR" \
    ${PROFILE:+--profile "$PROFILE"} --out "$D/kld.jsonl" "${EXTRA[@]}"
fi

# ---- 5b. paired (McNemar) counts against a control arm -------------------------------------------
# A row on its own can only say "this arm's agreement is 97.5%". The promotion question is "does this arm differ
# from the control", and because every arm is teacher-forced on the same token ids the honest test is paired:
# b = control right & arm wrong, c = control wrong & arm right.
#
# The rows already carry per-position top-1 (`positions_top1`), so the counts come straight out of the two
# kld.jsonl files: no hash dumps and no external tool needed. The external producer is only a fallback for rows
# without per-position data. Fail-soft on purpose - without the counts the README states the unpaired band and
# refuses a promotion verdict, which is better than failing a run that already produced its numbers.
PAIRED_WITH="${PAIRED_WITH:-}"
PAIRED_TOOL="${PAIRED_TOOL:-/tmp/<WORK_DIR>/wave6/paired-top1.py}"
if [ -n "$PAIRED_WITH" ]; then
  say "[5b] paired counts against $PAIRED_WITH"
  merged=0
  if [ -f "$PAIRED_WITH/kld.jsonl" ]; then
    if "$PY" - "$D" "$PAIRED_WITH" <<'PAIREDEOF'
import json, sys
from math import comb

d, control = sys.argv[1], sys.argv[2]
rows = [json.loads(l) for l in open(f"{d}/kld.jsonl").read().strip().splitlines() if l.strip()]
ctl = [json.loads(l) for l in open(f"{control}/kld.jsonl").read().strip().splitlines() if l.strip()]
mine, theirs = rows[-1], ctl[-1]
a, b = theirs.get("positions_top1"), mine.get("positions_top1")
if not a or not b or len(a) != len(b):
    print(f"no usable per-position data (control {len(a or [])}, arm {len(b or [])}): row stays unpaired")
    sys.exit(3)
# Equal length is not enough: the pairing is only valid on identical token ids. Two arms at the same chunk
# count but a different corpus (or a different tokenizer path) have the same array length and would otherwise
# pair position i against position i of different text.
ta, tb = theirs.get("tokens_sha256_16"), mine.get("tokens_sha256_16")
if ta != tb:
    print(f"token ids differ (control {ta}, arm {tb}): refusing to pair")
    sys.exit(4)
bb = sum(1 for x, y in zip(a, b) if x == 1 and y == 0)   # control right, arm wrong
cc = sum(1 for x, y in zip(a, b) if x == 0 and y == 1)   # control wrong, arm right
m = bb + cc
k = min(bb, cc)
p = 1.0 if m == 0 else min(1.0, 2.0 * sum(comb(m, i) for i in range(k + 1)) / 2 ** m)
mine.update({"discordant_b": bb, "discordant_c": cc, "mcnemar_exact_p": round(p, 6),
             "paired_with": control, "paired_source": "positions_top1",
             "verdict": "indistinguishable" if p >= 0.05 else "different"})
with open(f"{d}/kld.jsonl", "w") as fh:
    for r in rows:
        fh.write(json.dumps(r) + chr(10))
print(f"paired from positions_top1: b={bb} c={cc} m={m} exact p={p:.4f}")
PAIREDEOF
    then
      merged=1
      printf 'paired_with: %s (from positions_top1)\n' "$PAIRED_WITH" >>"$D/harness.txt"
    else
      say "     per-position data unusable: falling back to the producer"
    fi
  fi
  if [ "$merged" = 0 ]; then
    ctl_dumps=()
    if [ "$GATE_KLD" = 1 ]; then
      for f in "$PAIRED_WITH"/strata-c*.logits; do [ -e "$f" ] && ctl_dumps+=("$f"); done
    else
      for f in "$PAIRED_WITH"/strata-c*.hashes; do [ -e "$f" ] && ctl_dumps+=("$f"); done
    fi
    if [ -z "$PAIRED_TOOL" ] || [ ! -f "$PAIRED_TOOL" ]; then
      say "     no per-position rows and no producer at ${PAIRED_TOOL:-<unset>}: row stays unpaired"
      printf 'paired_with: unavailable (no per-position rows, no producer)\n' >>"$D/harness.txt"
    elif [ "${#ctl_dumps[@]}" -eq 0 ]; then
      say "     no per-position rows and $PAIRED_WITH has no strata-c*.$([ "$GATE_KLD" = 1 ] && echo logits || echo hashes): row stays unpaired"
      printf 'paired_with: unavailable (no per-position rows, no control dumps)\n' >>"$D/harness.txt"
    elif "$PY" "$PAIRED_TOOL" --base "$BASE" --control "${ctl_dumps[@]}" --arm "${DUMPS[@]}" \
           --json "$D/paired.json" >"$D/paired.log" 2>&1; then
      if "$PY" - "$D" "$PAIRED_WITH" <<'PAIREDEOF'
import json, sys
d, control = sys.argv[1], sys.argv[2]
rows = [json.loads(l) for l in open(f"{d}/kld.jsonl").read().strip().splitlines() if l.strip()]
paired = json.load(open(f"{d}/paired.json"))
keep = ("discordant_b", "discordant_c", "positions", "mcnemar_exact_p", "verdict",
        "control_agree", "arm_agree", "both_right", "both_wrong")
rows[-1].update({k: paired[k] for k in keep if k in paired})
rows[-1]["paired_with"] = control
rows[-1]["paired_source"] = "producer"
with open(f"{d}/kld.jsonl", "w") as fh:
    for r in rows:
        fh.write(json.dumps(r) + chr(10))
print("merged producer counts into the row")
PAIREDEOF
      then
        say "     paired via producer ($D/paired.json)"
        printf 'paired_with: %s (producer)\n' "$PAIRED_WITH" >>"$D/harness.txt"
      else
        say "     could not merge the producer's counts: row stays unpaired"
        printf 'paired_with: merge-failed (%s)\n' "$PAIRED_WITH" >>"$D/harness.txt"
      fi
    else
      say "     producer failed (see $D/paired.log): row stays unpaired"
      printf 'paired_with: failed (%s)\n' "$PAIRED_TOOL" >>"$D/harness.txt"
    fi
  fi
fi

# README.md in the shape the rest of logs/results uses; the numbers come from the row just written.
"$PY" - "$D" "$FLOOR_PCT" "$FLOOR_KLD" "$CHUNKS" "$N_CTX" "$GATE_KLD" <<'PYEOF'
import json, sys, datetime
def paired_lines(row, se):
    b = row.get("discordant_b")
    c = row.get("discordant_c")
    if b is None or c is None:
        return [
            "**Unpaired band.** This row carries no `discordant_b`/`discordant_c`, so the interval above is a",
            "one-sample binomial on this arm alone. Revision 2 wants a paired McNemar comparison against the",
            "floor over the same token ids; that needs those two counts from `qwen4-strata-kld.py compare`.",
            "Do not use this row for a promotion verdict until it does.",
            f"The one-sample binomial standard error at {row['positions']} positions is {se:.2f} points,",
            "so on this row alone a gap smaller than about twice that is noise. That is the weakest",
            "statement available and it is not a paired comparison.",
        ]
    m = int(b) + int(c)
    if m == 0:
        p_exact = 1.0
    else:
        # exact two-sided McNemar on the discordant pairs
        from math import comb
        k = min(int(b), int(c))
        p_exact = min(1.0, 2.0 * sum(comb(m, i) for i in range(k + 1)) / 2 ** m)
    paired_se = 100.0 * (m ** 0.5) / max(row["positions"], 1) if row.get("positions") else 0.0
    verdict = "inside noise" if p_exact >= 0.05 else "outside noise"
    return [
        f"**Paired (McNemar) against the floor:** discordant b={b} c={c}, m={m}, exact two-sided p={p_exact:.4f}"
        f" -> {verdict}.",
        f"Paired standard error from the discordant pairs is {paired_se:.2f} points at {row['positions']} positions.",
        "Only the paired number may be used to claim an arm differs from the control.",
        "This is one test. Comparing k arms is k or more tests, so name the single confirmatory comparison in",
        "advance and correct for multiplicity (Holm or Bonferroni) before calling any of them significant.",
    ]


d, floor_pct, floor_kld, chunks, n_ctx, gate_kld = sys.argv[1:7]
gate_kld = gate_kld == "1"
row = json.loads(open(f"{d}/kld.jsonl").read().strip().splitlines()[-1])
pct = 100.0 * row["top1_agree"]
se = 100.0 * (max(row["top1_agree"] * (1.0 - row["top1_agree"]), 1e-12) / max(row["positions"], 1)) ** 0.5
if gate_kld:
    kld_mean = row.get("kld_mean")
    kld_p99 = row.get("kld_p99")
    kld_max = row.get("kld_max")
    ppl = row.get("ppl")
    metric = row.get("metric", "unknown")
    candidate_kld_cell = f"{kld_mean:.6f}" if kld_mean is not None else "n/a"
    table_extra = ""
    explain = [
        f"The candidate is scored on full-vocab KLD + top-1 + PPL via `--score-logits` + `compare --follow --strict`.",
        f"`metric` in `kld.jsonl` is `{metric}`.",
        f"Candidate KLD: mean={kld_mean:.6f}, p99={kld_p99:.6f}, max={kld_max:.6f}; PPL={ppl:.4f}.",
        f"Reference floor KLD: {float(floor_kld):.6f}. The q8_0-KV yardstick is KLD well under 0.013.",
    ]
else:
    candidate_kld_cell = "n/a (top-1 only)"
    metric = row.get("metric", "unknown")
    explain = [
        "The candidate is scored on top-1, not KLD: the native engine has no path that dumps full-vocab",
        "logits for a batched teacher-forced pass, so `metric` in `kld.jsonl` is",
        f"`{metric}` (same shape as the Qwen4 gate).",
    ]
lines = [
    f"# Does Strata native preserve NemoChonk Nano? ({datetime.date.today().isoformat()})",
    "",
    "Same weights (`NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE`), same token ids, teacher-forced.",
    f"Reference: llama.cpp (vendor/llama.cpp-master-next, e5d71b589) f16 K/V, `--cpu-moe`,",
    f"`llama-perplexity --kl-divergence-base`, {chunks} chunks of {n_ctx} tokens from",
    "`logs/results/qwen4-kld-20261209/corpus.txt`, positions n_ctx/2..n_ctx-2 scored.",
    "",
    "| Arm | Top-1 agree | Positions | Mean KLD |",
    "|---|---|---|---|",
    f"| llama.cpp f16, rerun (noise floor) | {float(floor_pct):.1f}% | {(int(n_ctx)//2 - 1)*int(chunks)} | {float(floor_kld):.4f} |",
    f"| **{row['label']}** | **{pct:.1f}%** | {row['positions']} | {candidate_kld_cell} |",
    "",
    *explain,
    # Revision 2 of the arm plan asks for a PAIRED comparison (b/c discordant counts + McNemar), because the two
    # rows score the same token ids and independent bands overstate the noise. The compare tool does not emit
    # paired counts yet, so this prints whichever of the two the row actually supports and never dresses an
    # unpaired band up as a paired test.
    *paired_lines(row, se),
    "",
    "Reproduce:",
    "",
    "```bash",
    f"bash bench-models/nemochonk-kld.sh {chunks}",
    "```",
]
open(f"{d}/README.md", "w").write("\n".join(lines) + "\n")
print(f"wrote {d}/README.md")
PYEOF

say "done: $D/kld.jsonl"
