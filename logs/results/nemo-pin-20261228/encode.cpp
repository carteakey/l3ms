#include "mtmd-helper.h"
#include "llama.h"
#include <cassert>
#include <chrono>
#include <cstring>
#include <cstdio>
#include <string>

int main(int argc, char **argv) {
    assert(argc >= 6);
    llama_backend_init();
    auto mp = llama_model_default_params();
    mp.vocab_only = true;
    auto *model = llama_model_load_from_file(argv[1], mp);
    assert(model);
    char width[24] = {};
    assert(llama_model_meta_val_str(model, "nemochonk.embedding_length", width, sizeof(width)) > 0);
    assert(std::string(width) == "3072");
    auto cp = mtmd_context_params_default();
    cp.n_threads = 10;
    if (std::string(argv[4]) == "no-fa") cp.flash_attn_type = LLAMA_FLASH_ATTN_TYPE_DISABLED;
    cp.use_gpu = std::string(argv[4]) != "cpu";
    cp.on_demand = std::string(argv[4]) == "demand" || std::string(argv[4]) == "no-fa";
    auto *ctx = mtmd_init_from_file(argv[2], model, cp);
    assert(ctx);
    auto marker = mtmd_default_marker();
    mtmd_input_text text{marker, strlen(marker), false, true};
    for (int i = 5; i < argc; ++i) {
        auto img = mtmd_helper_bitmap_init_from_file(ctx, argv[i], false, mtmd_helper_init_opt_default());
        assert(img.bitmap);
        auto *chunks = mtmd_input_chunks_init();
        assert(mtmd_tokenize(ctx, chunks, &text, &img.bitmap, 1) == 0);
        int images = 0;
        for (size_t j = 0; j < mtmd_input_chunks_size(chunks); ++j) {
            auto chunk = mtmd_input_chunks_get(chunks, j);
            if (mtmd_input_chunk_get_type(chunk) != MTMD_INPUT_CHUNK_TYPE_IMAGE) continue;
            ++images;
            size_t n = mtmd_input_chunk_get_n_tokens(chunk);
            for (int k = 0; k < (cp.use_gpu ? 5 : 1); ++k) {
                auto start = std::chrono::steady_clock::now();
                assert(mtmd_encode_chunk(ctx, chunk) == 0);
                auto values = mtmd_get_output_embd(ctx);
                double sec = std::chrono::duration<double>(std::chrono::steady_clock::now()-start).count();
                printf("%d %d %zu %.6f\n", i-5, k, n, sec);
                fflush(stdout);
                if (k == 0) {
                    std::string path = std::string(argv[3]) + std::to_string(i-5) + ".bin";
                    auto f = fopen(path.c_str(), "wb");
                    // Vocab-only models report width zero. This projector outputs 3072 floats per token.
                    assert(values && n > 0);
                    size_t count = n * 3072;
                    assert(f && fwrite(values, sizeof(float), count, f) == count);
                    fclose(f);
                }
            }
        }
        assert(images == 1);
        mtmd_input_chunks_free(chunks);
        mtmd_bitmap_free(img.bitmap);
    }
    mtmd_free(ctx);
    llama_model_free(model);
    llama_backend_free();
}
