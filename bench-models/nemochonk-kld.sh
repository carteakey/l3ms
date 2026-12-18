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
# What the candidate can and cannot prove: the engine exposes no full-vocab logits dump over a path that
# survives batching, so it is scored on top-1 agreement (metric "top1-only (window hashes)", the same
# shape the Qwen4 gate uses), NOT on KLD. Mean KLD is produced for the reference and the floor only, so this
# gate must never be reported as a candidate-KLD pass; that needs a full-vocab candidate logits path first.
#
# Rows: $D/kld.jsonl, read by src/quality_results.rs (profile/date/top1_agree/floor/reference).
# Usage:
#   bash bench-models/nemochonk-kld.sh --dry-run          # print every command, touch nothing
#   REUSE_FLOOR=logs/results/nemochonk-kld-<date> bash bench-models/nemochonk-kld.sh 2   # a ladder arm, paired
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
#   - pair every arm with the control: the arm row carries discordant_b/discordant_c from `compare
#     --paired-with <row>`, and a REUSE_FLOOR arm picks the partner up automatically from <control D>/kld.jsonl.
#     Without a partner the row is written unpaired and its README says so; it cannot support a promotion
#     verdict. PAIRED_WITH=<row.json|row.jsonl> overrides the partner (last line of a .jsonl is used);
#     a partner without positions_top1, or one scored at another shape, is refused instead of guessed.
#   - give an arm its own eprof copy if it sets NC_EPROF_SAVE, else it re-calibrates the profile the next arm
#     scores with;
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

# ---- inputs --------------------------------------------------------------------------------------
MODEL="${NEMO_MODEL:-/mnt/media/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf}"
CORPUS="${CORPUS:-$REPO/logs/results/qwen4-kld-20261209/corpus.txt}"
REF_BIN="${REF_BIN:-$REPO/vendor/llama.cpp-master-next/build/bin/llama-perplexity}"
# Authority: vendor/strata-nemochonk-ab/src-v3 + build-v3 (nemostrata's CMake receipt), not the wave-1
# candidate tree. build-v3/strata-nemochonk carries the --score-tokens/--score-out patch.
CAND_SRC="${CAND_SRC:-$REPO/vendor/strata-nemochonk-ab/src-v3}"
CAND_BIN="${CAND_BIN:-$REPO/vendor/strata-nemochonk-ab/build-v3/strata-nemochonk}"
W="${W:-/mnt/dev/kld-tmp/nemochonk}"                  # scratch: base file + per-chunk token ids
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
  ctl_model=$(sed -n 's/^model: \(.*\) bytes .*/\1/p' "$REUSE_FLOOR/harness.txt")
  ctl_model_bytes=$(sed -n 's/^model: .* bytes \([0-9]*\)$/\1/p' "$REUSE_FLOOR/harness.txt")
  ctl_corpus=$(sed -n 's/^corpus: \(.*\) sha256_16 .*/\1/p' "$REUSE_FLOOR/harness.txt")
  ctl_corpus_sha=$(sed -n 's/^corpus: .* sha256_16 \([0-9a-f]*\)$/\1/p' "$REUSE_FLOOR/harness.txt")
  ctl_ref=$(sed -n 's/^reference_bin: \(.*\) sha256_16 .*/\1/p' "$REUSE_FLOOR/harness.txt")
  ctl_ref_sha=$(sed -n 's/^reference_bin: .* sha256_16 \([0-9a-f]*\)$/\1/p' "$REUSE_FLOOR/harness.txt")
  # Identity means the CONTENT of the inputs, not the paths: a corpus or model edited in place keeps its path and
  # changes its bytes, and comparing only paths (as this did) let an arm inherit a floor computed from other
  # data while its own harness.txt recorded the new data - a row that cannot be reproduced from either file.
  cur_model_bytes=$(stat -c %s "$MODEL" 2>/dev/null || echo unknown)
  cur_corpus_sha=$(sha256sum "$CORPUS" 2>/dev/null | cut -c1-16)
  cur_ref_sha=$(sha256sum "$REF_BIN" 2>/dev/null | cut -c1-16)
  bad=""
  [ -n "$ctl_chunks" ] || bad="chunks"
  [ -n "$ctl_nctx" ] || bad="${bad:-n_ctx}"
  [ -n "$ctl_model" ] || bad="${bad:-model}"
  [ -n "$ctl_corpus" ] || bad="${bad:-corpus}"
  [ -n "$ctl_ref" ] || bad="${bad:-reference_bin}"
  [ -n "$ctl_model_bytes" ] || bad="${bad:-model-bytes}"
  [ -n "$ctl_corpus_sha" ] || bad="${bad:-corpus-sha}"
  [ -n "$ctl_ref_sha" ] || bad="${bad:-reference-sha}"
  if [ -n "$bad" ]; then
    if [ "${FORCE_FLOOR_REUSE:-0}" != 1 ]; then
      echo "REUSE_FLOOR=$REUSE_FLOOR harness.txt is missing/unparsable '$bad': refusing (FORCE_FLOOR_REUSE=1 overrides)" >&2
      exit 2
    fi
  elif [ "$ctl_chunks" != "$CHUNKS" ] || [ "$ctl_nctx" != "$N_CTX" ] \
    || [ "$ctl_model" != "$MODEL" ] || [ "$ctl_model_bytes" != "$cur_model_bytes" ] \
    || [ "$ctl_corpus" != "$CORPUS" ] || [ "$ctl_corpus_sha" != "$cur_corpus_sha" ] \
    || [ "$ctl_ref" != "$REF_BIN" ] || [ "$ctl_ref_sha" != "$cur_ref_sha" ]; then
    if [ "${FORCE_FLOOR_REUSE:-0}" != 1 ]; then
      echo "REUSE_FLOOR=$REUSE_FLOOR does not match this arm's inputs: refusing (FORCE_FLOOR_REUSE=1 overrides)" >&2
      echo "  floor : chunks=$ctl_chunks n_ctx=$ctl_nctx model=$(basename "$ctl_model") bytes=$ctl_model_bytes" \
           "corpus=$(basename "$ctl_corpus") sha256_16=$ctl_corpus_sha" \
           "ref=$(basename "$ctl_ref") sha256_16=$ctl_ref_sha" >&2
      echo "  this  : chunks=$CHUNKS n_ctx=$N_CTX model=$(basename "$MODEL") bytes=$cur_model_bytes" \
           "corpus=$(basename "$CORPUS") sha256_16=$cur_corpus_sha" \
           "ref=$(basename "$REF_BIN") sha256_16=$cur_ref_sha" >&2
      exit 2
    fi
  fi
  FLOOR_REUSED=1
  FLOOR_LOG="$D/ref-rerun-floor.reused-from-$(basename "$REUSE_FLOOR").log"
fi
# ---- paired McNemar partner (--paired-with wiring) -------------------------------------------------
# discordant b/c only mean something between two rows scored over the SAME token ids, so the partner is normally
# the ladder's control row: the base, the token files and the floor are shared, so the ids are shared too, and
# qwen4-strata-kld.py refuses a pair whose position counts or tokens_sha256_16 differ. PAIRED_WITH=<row.json>
# names one explicitly (a saved row, or a .jsonl whose last line is used). Without a partner the row is written
# unpaired, and the README says so instead of dressing a one-sample band up as a paired test.
PAIRED_WITH="${PAIRED_WITH:-}"
PAIRED_ROW=""
PAIRED_WHY=""
if [ -z "$PAIRED_WITH" ] && [ -n "$REUSE_FLOOR" ] && [ -f "$REUSE_FLOOR/kld.jsonl" ]; then
  PAIRED_WITH="$REUSE_FLOOR/kld.jsonl"   # the ladder default: pair this arm against the control it reuses a floor from
fi
if [ -n "$PAIRED_WITH" ] && [ "$DRY" != 1 ]; then
  if [ ! -f "$PAIRED_WITH" ]; then
    PAIRED_WHY="no such file: $PAIRED_WITH"
  else
    mkdir -p "$D"
    # kld.jsonl is append-only, so the row to pair against is its last line; a single-row .json passes through.
    tail -1 "$PAIRED_WITH" > "$D/paired-with.json"
    if ! check=$( "$PY" -c 'import json,sys
try:
    r = json.load(open(sys.argv[1]))
except Exception as e:
    print("not JSON: %s" % e); raise SystemExit(1)
if not r.get("positions_top1"):
    print("row has no positions_top1 (written by a compare tool older than 49e1fd38)"); raise SystemExit(1)
print("ok")' "$D/paired-with.json" 2>&1 ); then
      PAIRED_WHY="$check"
    elif [ "$check" != "ok" ]; then
      PAIRED_WHY="$check"
    else
      PAIRED_ROW="$D/paired-with.json"
    fi
  fi
fi
PAIRED_ARGS=()
if [ -n "$PAIRED_ROW" ]; then PAIRED_ARGS=(--paired-with "$PAIRED_ROW"); fi
if [ "$DRY" = 1 ] && [ -n "$PAIRED_WITH" ]; then
  printf '      pairing: would use %s (last row), refused if it carries no positions_top1\n' "$PAIRED_WITH"
elif [ -n "$PAIRED_WHY" ]; then
  printf '      pairing: DISABLED (%s): this row will be unpaired\n' "$PAIRED_WHY"
elif [ -n "$PAIRED_ROW" ]; then
  printf '      pairing: against %s row %s\n' "$(basename "$PAIRED_WITH")" "$(sha256sum "$PAIRED_ROW" | cut -c1-16)"
else
  printf '      pairing: none requested (control arm: pass REUSE_FLOOR or PAIRED_WITH from later arms)\n'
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
if [ "$need_spill" = 1 ]; then export NC_SPILL_DIR="${NC_SPILL_DIR:-/mnt/media/nemo-spill}"; fi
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
    say "  (cd $(dirname "$CAND_BIN") && ${LAUNCH_PREFIX[*]} $CAND_BIN --model $MODEL ${CAND_ARGS[*]} \\"
    say "     --score-tokens $TOKDIR/chunk$c.tok --score-out $D/strata-c$c.hashes) > $D/strata-c$c.log 2>&1"
  done
  say "-- 5. score: top-1 agreement vs the reference, plus reference/floor in the same row --"
  say "  $PY $REPO/bench-models/qwen4-strata-kld.py compare $BASE $D/strata-c*.hashes --hashes \\"
  say "     --label strata-nemochonk --reference 'llama.cpp f16, same GGUF' --floor \$FLOOR --out $D/kld.jsonl \\"
  if [ -n "$PAIRED_ROW" ]; then
    say "     ${PAIRED_ARGS[*]}"
  elif [ -n "$PAIRED_WITH" ]; then
    say "     --paired-with $D/paired-with.json   (last row of $PAIRED_WITH)"
  else
    say "     (no --paired-with: this row would be unpaired)"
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

# Harness provenance: the audit (msg-adc6520e29c5 item 5) asks that a run directory record the exact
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
  printf 'model: %s bytes %s\n' "$MODEL" "$(stat -c %s "$MODEL" 2>/dev/null || echo unknown)"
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
  printf 'score_flags_in_binary: %s\n' "$(strings "$CAND_BIN" 2>/dev/null | grep -c 'score-tokens\|score-out')"
  printf 'label: %s\n' "${LABEL:-default}"
  # Which row this arm was paired against, so a report can say "b/c vs THAT row" and re-derive it later.
  if [ -n "$PAIRED_ROW" ]; then
    printf 'paired_with: %s row_sha256_16 %s source %s\n' "$(basename "$PAIRED_ROW")" \
      "$(sha256sum "$PAIRED_ROW" | cut -c1-16)" "${PAIRED_WITH:-}"
  elif [ -n "$PAIRED_WHY" ]; then
    printf 'paired_with: none (%s)\n' "$PAIRED_WHY"
  else
    printf 'paired_with: none (no REUSE_FLOOR kld.jsonl and no PAIRED_WITH)\n'
  fi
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
want_base_id="chunks=$CHUNKS n_ctx=$N_CTX model=$MODEL bytes=$(stat -c %s "$MODEL" 2>/dev/null || echo unknown) corpus=$CORPUS sha256_16=$(sha256sum "$CORPUS" 2>/dev/null | cut -c1-16) reference_bin=$REF_BIN sha256_16=$(sha256sum "$REF_BIN" 2>/dev/null | cut -c1-16)"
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
  out="$D/strata-c$c.hashes"
  say "[4/5] candidate chunk $c -> $out"
  ( cd "$(dirname "$CAND_BIN")" && "${LAUNCH_PREFIX[@]}" "$CAND_BIN" --model "$MODEL" \
      "${CAND_ARGS[@]}" --score-tokens "$TOKDIR/chunk$c.tok" --score-out "$out" ) \
      >"$D/strata-c$c.log" 2>&1 || { say "chunk $c failed (see $D/strata-c$c.log)"; tail -20 "$D/strata-c$c.log"; exit 1; }
  DUMPS+=("$out")
done

# ---- 5. score ----------------------------------------------------------------------------------
say "[5/5] scoring against the reference"
EXTRA=()
ENGINE_BUILD="$(bench_engine_build "$CAND_BIN" 2>/dev/null || true)"
[ -n "$ENGINE_BUILD" ] && EXTRA+=(--engine-build "$ENGINE_BUILD")
"$PY" "$REPO/bench-models/qwen4-strata-kld.py" compare "$BASE" "${DUMPS[@]}" --hashes \
  --label "${LABEL:-strata-nemochonk}" --reference "llama.cpp f16, same GGUF" --floor "$FLOOR" \
  ${PROFILE:+--profile "$PROFILE"} --out "$D/kld.jsonl" "${PAIRED_ARGS[@]+"${PAIRED_ARGS[@]}"}" "${EXTRA[@]}" \
  || { say "error: scoring failed (a pairing refusal also lands here: mismatched positions or token streams)"; \
       say "       see the compare output above; the row was not written"; exit 1; }

# README.md in the shape the rest of logs/results uses; the numbers come from the row just written.
"$PY" - "$D" "$FLOOR_PCT" "$FLOOR_KLD" "$CHUNKS" "$N_CTX" <<'PYEOF'
import json, sys, datetime
def paired_lines(row, se):
    b = row.get("discordant_b")
    c = row.get("discordant_c")
    if b is None or c is None:
        return [
            "**Unpaired band.** This row carries no `discordant_b`/`discordant_c`, which means no partner row was",
            "handed to `compare --paired-with`: pass `PAIRED_WITH=<row>`, or `REUSE_FLOOR=<control D>` with its",
            "`kld.jsonl` present. The interval above is a one-sample binomial on this arm alone.",
            "Do not use this row for a promotion verdict until it is paired.",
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
        f"**Paired (McNemar) against `{row.get('paired_label') or 'the partner row'}`:** "
        f"discordant b={b} c={c}, m={m}, p={row.get('mcnemar_p', p_exact):.4f}"
        f" ({row.get('mcnemar_method', 'exact binomial')})"
        f" -> {verdict}.",
        f"Paired standard error from the discordant pairs is {paired_se:.2f} points at {row['positions']} positions.",
        "Only the paired number may be used to claim an arm differs from the control.",
    ]


d, floor_pct, floor_kld, chunks, n_ctx = sys.argv[1:6]
row = json.loads(open(f"{d}/kld.jsonl").read().strip().splitlines()[-1])
pct = 100.0 * row["top1_agree"]
se = 100.0 * (max(row["top1_agree"] * (1.0 - row["top1_agree"]), 1e-12) / max(row["positions"], 1)) ** 0.5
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
    f"| **{row['label']}** | **{pct:.1f}%** | {row['positions']} | n/a (top-1 only) |",
    "",
    "The candidate is scored on top-1, not KLD: the native engine has no path that dumps full-vocab",
    "logits for a batched teacher-forced pass, so `metric` in `kld.jsonl` is",
    f"`{row['metric']}` (same shape as the Qwen4 gate).",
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
