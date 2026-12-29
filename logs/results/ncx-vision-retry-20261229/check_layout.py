"""Cross-check measured resident scratch requests for the 1288 x 728 fixture."""
from pathlib import Path
import re

def scratch_bytes(width, height, element, heads):
    patches = (width // 14) * (height // 14)
    tokens = patches // 4
    sizes = [
        3 * height * width * 4,
        patches * 588 * element,
        *([patches * 2048 * element] * 6),
        *([patches * 6144 * element] * 2),
        patches**2 * heads * 4,
        patches**2 * heads * element,
        tokens * 4 * 2048 * element,
        tokens * 2048 * element,
        tokens * 3072 * element,
        tokens * 3072 * element,
        tokens * 3072 * 2,
    ]
    return sum((size + 255) // 256 * 256 for size in sizes)


if __name__ == "__main__":
    log = Path(__file__).with_name("receipts.txt").read_text()
    retries = re.findall(r"bytes/element=(\d+) heads=(\d+) need=(\d+) free=(\d+)", log)
    assert retries
    for attempt in retries:
        element, heads, need, free = map(int, attempt)
        assert need == scratch_bytes(1288, 728, element, heads)
        print(f"{element * 8} bits, {heads} heads, {need/2**20:.1f} MiB needed, {free/2**20:.1f} MiB free")
