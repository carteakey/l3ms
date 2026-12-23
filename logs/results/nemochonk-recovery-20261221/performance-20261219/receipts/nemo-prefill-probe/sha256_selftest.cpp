// CPU-only self-test for nc_probe_sha256.hpp (FIPS 180-4 classic vectors).
// Build: g++ -std=c++20 -O2 -I<worktree>/engine/src/nemochonk sha256_selftest.cpp -o sha256_selftest
// This is NOT the probe and NOT a GPU executable: it contains no CUDA code and touches no GPU.
#include "nc_probe_sha256.hpp"
#include <cstdio>
#include <cstring>

int main() {
    struct { const char* msg; const char* want; } vectors[] = {
        {"", "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"},
        {"abc", "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"},
        {"abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq",
         "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1"},
        {"abcdefghbcdefghicdefghijdefghijkefghijklfghijklmghijklmnhijklmnoijklmnopjklmnopqklmnopqrlmnopqrsmnopqrstnopqrstu",
         "cf5b16a778af8380036ce59e7b0492370b249b11e8f07a51afac45037afee9d1"},
    };
    int fails = 0;
    for (const auto& v : vectors) {
        const std::string got = nc_probe::sha256_hex((const uint8_t*)v.msg, std::strlen(v.msg));
        const bool ok = got == v.want;
        std::printf("vector len=%3zu %s\n  got  %s\n  want %s\n", std::strlen(v.msg), ok ? "OK  " : "FAIL", got.c_str(), v.want);
        if (!ok) ++fails;
    }
    // Incremental-update equivalence: one-shot vs byte-at-a-time must agree.
    const char* msg = "abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq";
    nc_probe::Sha256 s;
    for (const char* p = msg; *p; ++p) s.update((const uint8_t*)p, 1);
    uint8_t dig[32];
    s.finish(dig);
    char hex[65];
    for (int i = 0; i < 32; ++i) std::snprintf(hex + 2 * i, 3, "%02x", dig[i]);
    hex[64] = '\0';
    const bool inc_ok = std::strcmp(hex, vectors[2].want) == 0;
    std::printf("incremental update equivalence: %s\n", inc_ok ? "OK" : "FAIL");
    if (!inc_ok) ++fails;
    std::printf("sha256 selftest: %s (%d failure(s))\n", fails == 0 ? "PASS" : "FAIL", fails);
    return fails == 0 ? 0 : 1;
}
