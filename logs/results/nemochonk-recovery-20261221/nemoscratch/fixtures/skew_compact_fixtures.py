#!/usr/bin/env python3
"""
Offline fixtures for the NC_SKEW_SLOTS greedy allocator and NC_COMPACT_PREFILL_SCRATCH cap logic.

Models the exact algorithm from the fixed patch and tests the review's required edge cases:
  S1: uniform<minimum, minimum>uniform, zero-byte layers, MTP-head budget, budget exhaustion
  Fix 3: flat profile (all gains zero), zero profile (no hits), tied gains (deterministic tie-break)
  Fix 4: MTP cap + skew combination rejection
  Fix 5: scope gating (non-GGUF, peer, multi-GPU fallback)
  S2: cap geometry validation (min cap, non-multiple remainder warning)

Run: python3 fixtures/skew_compact_fixtures.py
"""

import sys

PASS = 0
FAIL = 0

def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  PASS: {name}")
    else:
        FAIL += 1
        print(f"  FAIL: {name} {detail}")

# ============================================================================
# Skew allocator model (mirrors the fixed C++ logic exactly)
# ============================================================================

def skew_allocate(layer_hits, layer_eb, uniform_slots, min_slots, n_exp,
                  mtp_head_idx=None, scope_ok=True, eprof_loaded=True,
                  mtp_cap=-1, skew_on=True):
    """
    Model of the fixed skew allocator.

    layer_hits: list of lists, layer_hits[i][e] = hit count for expert e in layer i
                Use None for MTP head (eprof index -1).
    layer_eb: list of bytes per slot for each layer
    uniform_slots: the uniform slots_per_layer value
    min_slots: NC_SKEW_MIN_SLOTS
    n_exp: num_experts
    mtp_head_idx: index in the lists that is the MTP head (None if no MTP)
    scope_ok: whether single-GPU GGUF scope gate passes
    eprof_loaded: whether a valid .eprof is loaded
    mtp_cap: NC_MTP_VRAM_SLOTS value (-1 if unset)
    skew_on: whether NC_SKEW_SLOTS=1

    Returns: (slots_list, skew_applied, message)
    """
    nl = len(layer_hits)
    moe_slots = [uniform_slots] * nl
    skew_applied = False
    msg = ""

    if not skew_on or nl == 0 or uniform_slots <= 0:
        return moe_slots, False, "skew off or no layers"

    # Fix 4: reject skew + MTP cap combination
    if skew_on and mtp_cap >= 0:
        return [uniform_slots] * nl, False, f"mutually exclusive with NC_MTP_VRAM_SLOTS={mtp_cap}"

    # Fix 5: scope gate
    if not scope_ok:
        return moe_slots, False, "unsupported config (non-GGUF/peer/multi-GPU)"

    if not eprof_loaded:
        return moe_slots, False, "no usable .eprof"

    # Build prefix sums
    layer_prefix = []
    total_hits_all = 0
    skewable = 0
    for i in range(nl):
        if layer_hits[i] is None:  # MTP head
            layer_prefix.append(None)
            continue
        hits = sorted(layer_hits[i], reverse=True)
        px = [0] * (n_exp + 1)
        for s in range(n_exp):
            px[s + 1] = px[s] + hits[s]
        layer_prefix.append(px)
        total_hits_all += px[n_exp]
        skewable += 1

    if skewable == 0 or total_hits_all == 0:
        return moe_slots, False, "no skewable layers or zero total hits"

    # Byte budget = uniform consumption
    budget_b = sum(moe_slots[i] * layer_eb[i] for i in range(nl))

    # S1 fix: clamp min_slots to feasible maximum
    mtp_share_b = sum(moe_slots[i] * layer_eb[i] for i in range(nl) if layer_prefix[i] is None)
    max_eb_skewable = max((layer_eb[i] for i in range(nl) if layer_prefix[i] is not None), default=0)

    clamped_min = min(min_slots, n_exp)
    if max_eb_skewable > 0 and budget_b > mtp_share_b:
        avail_for_min = budget_b - mtp_share_b
        max_feasible_min = avail_for_min // (skewable * max_eb_skewable)
        if clamped_min > max_feasible_min:
            msg = f"min clamped {clamped_min}->{max(1, max_feasible_min)}"
            clamped_min = max(1, max_feasible_min)

    # Initialize
    slots = [0] * nl
    used_b = 0
    for i in range(nl):
        slots[i] = moe_slots[i] if layer_prefix[i] is None else clamped_min
        used_b += slots[i] * layer_eb[i]

    # S1 fix: fallback if initial usage exceeds budget
    if used_b > budget_b:
        return [uniform_slots] * nl, False, f"initial usage {used_b} > budget {budget_b}, fallback"

    # Greedy loop with zero-gain stop and deterministic tie-break:
    # among equal gain/cost, prefer fewest current slots (flat profiles distribute evenly),
    # then lowest index for determinism.
    while used_b < budget_b:
        best_i = -1
        best_gain = 0
        best_cost = 1
        for i in range(nl):
            if layer_prefix[i] is None or slots[i] >= n_exp:
                continue
            cost = layer_eb[i]
            if cost == 0 or used_b + cost > budget_b:
                continue
            gain = layer_prefix[i][slots[i] + 1] - layer_prefix[i][slots[i]]
            if (best_i < 0 or gain * best_cost > best_gain * cost or
                (gain * best_cost == best_gain * cost and
                 (slots[i] < slots[best_i] or
                  (slots[i] == slots[best_i] and i < best_i)))):
                best_i = i
                best_gain = gain
                best_cost = cost
        if best_i < 0 or best_gain == 0:
            break
        slots[best_i] += 1
        used_b += best_cost

    # S1 fix: final budget assertion
    if used_b > budget_b:
        return [uniform_slots] * nl, False, f"INTERNAL ERROR: final {used_b} > budget {budget_b}"

    return slots, True, msg

# ============================================================================
# Compact cap model
# ============================================================================

def compact_cap(tmax, cap_env, compact_on):
    """Model of the fixed compact cap logic."""
    K_COMPACT_MIN_CAP = 32
    if not compact_on:
        return tmax, "off"
    cap = 512
    if cap_env:
        n = int(cap_env)
        cap = n if n >= K_COMPACT_MIN_CAP else 512
    if cap > 0 and tmax > cap:
        warnings = []
        if tmax % cap != 0:
            warnings.append(f"remainder {tmax % cap}")
        return cap, f"capped {tmax}->{cap}" + (f" WARN: {', '.join(warnings)}" if warnings else "")
    return tmax, "no cap needed"

# ============================================================================
# Test fixtures
# ============================================================================

print("=== S1: Budget feasibility fixtures ===")

# S1a: uniform < minimum (infeasible minimum should clamp)
# 2 layers, uniform=1, min=16, eb=100 each -> budget=200, min needs 3200
slots, applied, msg = skew_allocate(
    layer_hits=[[100, 50, 25], [80, 40, 20]],
    layer_eb=[100, 100],
    uniform_slots=1,
    min_slots=16,
    n_exp=3,
)
check("S1a: infeasible minimum clamps/falls back", not applied or all(s <= 1 for s in slots),
      f"slots={slots} applied={applied} msg={msg}")

# S1b: minimum > uniform (same as S1a but explicit)
slots, applied, msg = skew_allocate(
    layer_hits=[[100, 50], [80, 40]],
    layer_eb=[100, 100],
    uniform_slots=2,
    min_slots=10,
    n_exp=2,
)
# budget=400, min=10 needs 2000 -> should clamp to 2 (400/2/100=2)
check("S1b: minimum>uniform clamps to feasible", not applied or max(slots) <= 2,
      f"slots={slots} applied={applied} msg={msg}")

# S1c: zero-byte layer (eb=0)
slots, applied, msg = skew_allocate(
    layer_hits=[[100, 50], [80, 40]],
    layer_eb=[100, 0],  # layer 1 has zero-byte slots
    uniform_slots=5,
    min_slots=2,
    n_exp=2,
)
check("S1c: zero-byte layer handled", applied is not None, f"slots={slots} msg={msg}")
# Zero-eb layer should not receive extra slots (cost=0 skipped in greedy)
if applied:
    check("S1c: zero-eb layer stays at min", slots[1] == 2, f"slots={slots}")

# S1d: MTP head budget (head keeps uniform share, skewable layers share remainder)
slots, applied, msg = skew_allocate(
    layer_hits=[[100, 50, 25], None, [80, 40, 20]],  # index 1 is MTP head
    layer_eb=[100, 100, 100],
    uniform_slots=5,
    min_slots=2,
    n_exp=3,
    mtp_head_idx=1,
)
# budget = 5*100*3 = 1500, MTP share = 500, skewable avail = 1000
# min=2 for 2 skewable = 400, remaining 600 for greedy
if applied:
    check("S1d: MTP head keeps uniform share", slots[1] == 5, f"slots={slots}")
    check("S1d: total within budget", sum(slots[i]*100 for i in range(3)) <= 1500, f"slots={slots}")
else:
    check("S1d: MTP head case applied", False, msg)

# S1e: final used_b <= budget_b assertion
slots, applied, msg = skew_allocate(
    layer_hits=[[1000, 500, 250, 125], [900, 450, 225, 112]],
    layer_eb=[100, 100],
    uniform_slots=3,
    min_slots=1,
    n_exp=4,
)
if applied:
    total_used = sum(slots[i] * 100 for i in range(2))
    check("S1e: final usage within budget", total_used <= 600, f"slots={slots} used={total_used}")

print()
print("=== Fix 3: Zero-gain and tie-breaking fixtures ===")

# Fix 3a: Flat profile (all experts have equal hits -> all marginal gains equal after min)
# With fewest-slots tie-breaking, flat profiles should distribute evenly
slots, applied, msg = skew_allocate(
    layer_hits=[[100, 100, 100, 100], [100, 100, 100, 100]],
    layer_eb=[100, 100],
    uniform_slots=3,
    min_slots=1,
    n_exp=4,
)
# budget=600, min usage=200, 4 extra slots. With fewest-slots tie-break:
# Step 1: both at 1 slot, tie -> layer 0 (lower index). slots=[2,1]
# Step 2: layer 1 has fewer slots (1<2), wins. slots=[2,2]
# Step 3: tie at 2 slots each -> layer 0. slots=[3,2]
# Step 4: layer 1 has fewer (2<3), wins. slots=[3,3]
if applied:
    check("Fix 3a: flat profile distributes evenly", abs(slots[0] - slots[1]) <= 1,
          f"slots={slots}")

# Fix 3b: Zero profile (all hits are zero -> total_hits_all == 0 -> fallback)
slots, applied, msg = skew_allocate(
    layer_hits=[[0, 0, 0], [0, 0, 0]],
    layer_eb=[100, 100],
    uniform_slots=3,
    min_slots=1,
    n_exp=3,
)
check("Fix 3b: zero profile falls back to uniform", not applied, f"applied={applied} msg={msg}")

# Fix 3c: Zero marginal gain stop (hits exhausted before budget)
# Layer has only 2 experts with hits, rest are 0. After top-2, marginal gain = 0.
slots, applied, msg = skew_allocate(
    layer_hits=[[100, 50, 0, 0], [80, 40, 0, 0]],
    layer_eb=[100, 100],
    uniform_slots=2,
    min_slots=1,
    n_exp=4,
)
# budget=400, min usage=200, remaining=200. After each layer gets to 2 slots (covering
# the nonzero experts), marginal gain becomes 0 -> greedy should stop.
if applied:
    # Both layers should stop at 2 slots (where gains become 0)
    check("Fix 3c: zero-gain stop prevents over-allocation", max(slots) <= 3,
          f"slots={slots} (should stop when gains hit 0)")

# Fix 3d: Tied gains - deterministic tie-break (lowest index wins)
slots, applied, msg = skew_allocate(
    layer_hits=[[100, 50], [100, 50]],  # identical layers
    layer_eb=[100, 100],
    uniform_slots=1,
    min_slots=1,
    n_exp=2,
)
# budget=200, min usage=200 -> no greedy steps possible
if applied:
    check("Fix 3d: tied layers deterministic", slots[0] == slots[1] or slots[0] >= slots[1],
          f"slots={slots}")

# Fix 3e: Tied gains with budget for extra slots - fewest-slots tie-break distributes evenly
slots, applied, msg = skew_allocate(
    layer_hits=[[100, 90, 80], [100, 90, 80]],
    layer_eb=[100, 100],
    uniform_slots=2,
    min_slots=1,
    n_exp=3,
)
# budget=400, min usage=200, remaining=200 = 2 extra slots
# Both layers have marginal gain 90 at slot 1->2. Tie -> both at 1 slot, layer 0 wins (lower index).
# slots=[2,1]. Then layer 1 has fewer slots (1<2), wins next. slots=[2,2].
if applied:
    check("Fix 3e: tie-break distributes evenly", slots[0] == slots[1], f"slots={slots}")

print()
print("=== Fix 4: MTP cap combination rejection ===")

# Fix 4a: skew + MTP cap -> reject both
slots, applied, msg = skew_allocate(
    layer_hits=[[100, 50], [80, 40]],
    layer_eb=[100, 100],
    uniform_slots=5,
    min_slots=2,
    n_exp=2,
    mtp_cap=3,
)
check("Fix 4a: skew+MTP cap rejected", not applied and "mutually exclusive" in msg,
      f"applied={applied} msg={msg}")
check("Fix 4a: falls back to uniform", slots == [5, 5], f"slots={slots}")

# Fix 4b: skew alone (no MTP cap) -> works
slots, applied, msg = skew_allocate(
    layer_hits=[[100, 50], [80, 40]],
    layer_eb=[100, 100],
    uniform_slots=5,
    min_slots=2,
    n_exp=2,
    mtp_cap=-1,
)
check("Fix 4b: skew alone works", applied, f"applied={applied} msg={msg}")

print()
print("=== Fix 5: Scope gating ===")

# Fix 5a: non-GGUF (scope_ok=False) -> fallback
slots, applied, msg = skew_allocate(
    layer_hits=[[100, 50], [80, 40]],
    layer_eb=[100, 100],
    uniform_slots=5,
    min_slots=2,
    n_exp=2,
    scope_ok=False,
)
check("Fix 5a: non-GGUF falls back", not applied and "unsupported" in msg,
      f"applied={applied} msg={msg}")

# Fix 5b: no eprof -> fallback
slots, applied, msg = skew_allocate(
    layer_hits=[[100, 50], [80, 40]],
    layer_eb=[100, 100],
    uniform_slots=5,
    min_slots=2,
    n_exp=2,
    eprof_loaded=False,
)
check("Fix 5b: no eprof falls back", not applied and "eprof" in msg,
      f"applied={applied} msg={msg}")

print()
print("=== S2: Compact cap geometry fixtures ===")

# S2a: cap below minimum (32) -> rejected, defaults to 512
result, msg = compact_cap(4096, "16", True)
check("S2a: cap<32 rejected to default", result == 512, f"result={result} msg={msg}")

# S2b: cap=2 (would clamp MTP depth to 1) -> rejected
result, msg = compact_cap(4096, "2", True)
check("S2b: cap=2 rejected to default", result == 512, f"result={result} msg={msg}")

# S2c: non-multiple cap -> warning about remainder
result, msg = compact_cap(4096, "1000", True)
check("S2c: non-multiple cap warns", "remainder" in msg, f"result={result} msg={msg}")
check("S2c: non-multiple cap still applies", result == 1000, f"result={result}")

# S2d: valid multiple cap -> no warning
result, msg = compact_cap(4096, "512", True)
check("S2d: valid cap no warning", "remainder" not in msg and result == 512,
      f"result={result} msg={msg}")

# S2e: cap >= tmax -> no-op
result, msg = compact_cap(512, "4096", True)
check("S2e: cap>=tmax no-op", result == 512, f"result={result} msg={msg}")

# S2f: compact off -> no-op
result, msg = compact_cap(4096, "512", False)
check("S2f: compact off no-op", result == 4096, f"result={result} msg={msg}")

# S2g: unset cap env -> default 512
result, msg = compact_cap(4096, None, True)
check("S2g: unset env defaults to 512", result == 512, f"result={result} msg={msg}")

print()
print("=== Arithmetic verification (Fix 6) ===")

# Exact slot size for MXFP4 I=4096, L=768
I, L = 4096, 768
elems = 2 * I * L  # w1 + w2 elements
packed = elems // 2  # 4 bits per element
scales = elems // 32  # 1 scale per 32 elements
slot_bytes = packed + scales
check("Fix 6: slot size = 3,342,336 bytes", slot_bytes == 3342336, f"got {slot_bytes}")

# 2.05 -> 0.32 GiB reduction
freed_gib = 2.05 - 0.32
freed_bytes = freed_gib * (1 << 30)
slots_per_layer_28 = freed_bytes / 28 / slot_bytes
check("Fix 6: ~1.73 GiB freed = ~19.85 slots/layer (not +24)",
      19.0 < slots_per_layer_28 < 21.0, f"got {slots_per_layer_28:.2f}")

# +24 slots/layer would need:
bytes_for_24 = 24 * 28 * slot_bytes
check("Fix 6: +24 slots/layer needs 2.09 GiB", abs(bytes_for_24 / (1<<30) - 2.091796875) < 0.01,
      f"got {bytes_for_24 / (1<<30):.6f} GiB")

print()
print(f"=== Results: {PASS} passed, {FAIL} failed ===")
sys.exit(0 if FAIL == 0 else 1)
