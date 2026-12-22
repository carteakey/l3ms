// Size-only gallocr plan of the sparse-attention mask subgraph (no tensor memory is allocated).
#include "ggml.h"
#include "ggml-alloc.h"
#include "ggml-cpu.h"
#include <cstdio>
#include <cstdlib>
#include <initializer_list>
static size_t plan(int64_t n_kv, int64_t T, bool direct, int layers) {
    ggml_context * ctx = ggml_init({ 4u << 20, nullptr, true });
    ggml_cgraph * gf = ggml_new_graph_custom(ctx, 1024, false);
    auto cache = [&](ggml_tensor * t) { t->data = (void *) 64; return t; }; // lives outside the compute buffer
    ggml_tensor * base = ggml_new_tensor_4d(ctx, GGML_TYPE_F16, n_kv, T, 1, 1);
    ggml_set_input(base);
    ggml_tensor * prev = ggml_new_tensor_2d(ctx, GGML_TYPE_F32, 3072, T);
    ggml_set_input(prev);
    ggml_tensor * wo = cache(ggml_new_tensor_2d(ctx, GGML_TYPE_F32, 4096, 3072));
    for (int il = 0; il < layers; ++il) {
        ggml_tensor * q  = ggml_new_tensor_4d(ctx, GGML_TYPE_F32, 128, 8, T, 1);      cache(q);
        ggml_tensor * w  = ggml_new_tensor_4d(ctx, GGML_TYPE_F32, 8, T, 1, 1);        cache(w);
        ggml_tensor * ik = cache(ggml_new_tensor_4d(ctx, GGML_TYPE_F16, 128, 1, n_kv, 1));
        ggml_tensor * k  = cache(ggml_new_tensor_3d(ctx, GGML_TYPE_Q8_0, 256, n_kv, 1));
        ggml_tensor * aq = ggml_new_tensor_3d(ctx, GGML_TYPE_F32, 256, T, 16);        ggml_set_input(aq);
        ggml_tensor * sc = ggml_lightning_indexer(ctx, q, ik, w, base);
        ggml_tensor * id = ggml_top_k(ctx, sc, 2048);
        ggml_tensor * m  = base;
        if (!direct) {
            m = ggml_top_k_mask(ctx, base, ggml_reshape_4d(ctx, id, 2048, T, 1, 1), nullptr, nullptr, nullptr);
        }
        ggml_tensor * out = ggml_flash_attn_ext(ctx, aq, k, k, m, 1.0f, 0.0f, 0.0f);
        if (direct) {
            out->src[8] = id; // stand-in for the index input: only its lifetime matters here
        }
        // consume the attention output like the output projection does, so it does not pin allocator space
        prev = ggml_add(ctx, prev, ggml_mul_mat(ctx, wo, ggml_reshape_2d(ctx, out, 4096, T)));
        ggml_build_forward_expand(gf, prev);
    }
    ggml_gallocr_t ga = ggml_gallocr_new(ggml_backend_cpu_buffer_type());
    size_t size = 0;
    ggml_gallocr_reserve_n_size(ga, gf, nullptr, nullptr, &size);
    ggml_gallocr_free(ga);
    ggml_free(ctx);
    return size;
}
int main() {
    for (int layers : {1, 2, 8}) for (int64_t n_kv : {131072}) {
        for (int64_t T : {512, 2048, 4096}) {
            const double a = plan(n_kv, T, false, layers)/1048576.0, b = plan(n_kv, T, true, layers)/1048576.0;
            printf("layers=%d n_kv=%6ld T=%4ld  mask=%8.1f MiB  direct=%8.1f MiB  diff=%7.1f  (score %7.1f, one mask %6.1f)\n",
                    layers, (long) n_kv, (long) T, a, b, a - b, n_kv*T*4/1048576.0, n_kv*T*2/1048576.0);
        }
    }
}
