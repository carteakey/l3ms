// Plan the served decoder graph's compute buffers from a GGUF header, with a stand-in "CUDA0" device.
// no_alloc: no weights, KV or compute memory, and no GPU. Placement, scheduler copies, the MoE cache graph and
// CUDA's flash-attn output padding are reproduced; CUDA graph_optimize dependencies are not.
// Usage: plan-graph model.gguf n_ubatch [top] [moe_cache_MiB]
#include <sstream>
#include <mutex>
#include <thread>
#include <array>
#include <unordered_map>
#define private public // the scheduler, to ask where a tensor runs
#include "llama.h"
#include "llama-context.h"
#undef private
#include "ggml-backend-impl.h"
#include "ggml-cpu.h"
#include "llama-memory.h"
#include "ggml-backend.h"
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <initializer_list>
#include <map>
#include <memory>
#include <set>
#include <string>
#include <vector>

// ---- stand-in GPU ----
static ggml_backend_dev_t fake_dev();

static ggml_backend_buffer_type_t fake_buft(bool host) {
    static ggml_backend_buffer_i buf_iface = [] {
        ggml_backend_buffer_i i = {};
        i.free_buffer   = [](ggml_backend_buffer_t) {};
        i.get_base      = [](ggml_backend_buffer_t) { return (void *) 0x1000; };
        i.memset_tensor = [](ggml_backend_buffer_t, ggml_tensor *, uint8_t, size_t, size_t) {};
        i.set_tensor    = [](ggml_backend_buffer_t, ggml_tensor *, const void *, size_t, size_t) {};
        i.get_tensor    = [](ggml_backend_buffer_t, const ggml_tensor *, void *, size_t, size_t) {};
        i.clear         = [](ggml_backend_buffer_t, uint8_t) {};
        return i;
    }();
    static ggml_backend_buffer_type bufts[2];
    static bool init = false;
    if (!init) {
        init = true;
        for (int h = 0; h < 2; ++h) {
            ggml_backend_buffer_type_i & i = bufts[h].iface;
            i = {};
            i.alloc_buffer  = [](ggml_backend_buffer_type_t t, size_t size) { return ggml_backend_buffer_init(t, buf_iface, nullptr, size); };
            i.get_alignment = [](ggml_backend_buffer_type_t) { return (size_t) 128; };
            bufts[h].device = fake_dev();
        }
        bufts[0].iface.get_name = [](ggml_backend_buffer_type_t) { return "CUDA0"; };
        bufts[1].iface.get_name = [](ggml_backend_buffer_type_t) { return "CUDA_Host"; };
        bufts[1].iface.is_host  = [](ggml_backend_buffer_type_t) { return true; };
        // as ggml_backend_cuda_buffer_type_get_alloc_size: flash attention keeps F16 copies of quantized K/V behind its output
        bufts[0].iface.get_alloc_size = [](ggml_backend_buffer_type_t, const ggml_tensor * t) {
            size_t size = ggml_nbytes(t);
            if (t->op == GGML_OP_FLASH_ATTN_EXT) {
                for (int s : { 1, 2 }) {
                    if (t->src[s]->type != GGML_TYPE_F16) { size += ggml_nelements(t->src[s])*2 + 256; }
                }
            }
            return size;
        };
    }
    return &bufts[host];
}

static ggml_backend_dev_t fake_dev() {
    static ggml_backend_device dev;
    static ggml_backend_reg reg;
    static bool init = false;
    if (!init) {
        init = true;
        reg.api_version = GGML_BACKEND_API_VERSION;
        reg.iface.get_name         = [](ggml_backend_reg_t) { return "CUDA"; };
        reg.iface.get_device_count = [](ggml_backend_reg_t) { return (size_t) 1; };
        reg.iface.get_device       = [](ggml_backend_reg_t, size_t) { return &dev; };
        reg.iface.get_proc_address = [](ggml_backend_reg_t, const char *) { return (void *) nullptr; };
        dev.reg = &reg;
        ggml_backend_device_i & i = dev.iface;
        i.get_name        = [](ggml_backend_dev_t) { return "CUDA0"; };
        i.get_description = [](ggml_backend_dev_t) { return "stand-in"; };
        i.get_memory      = [](ggml_backend_dev_t, size_t * f, size_t * t) { *f = *t = 12ull << 30; };
        i.get_type        = [](ggml_backend_dev_t) { return GGML_BACKEND_DEVICE_TYPE_GPU; };
        i.get_props       = [](ggml_backend_dev_t, ggml_backend_dev_props * p) {
            *p = {};
            p->name = "CUDA0"; p->description = "stand-in"; p->type = GGML_BACKEND_DEVICE_TYPE_GPU;
            p->memory_free = p->memory_total = 12ull << 30;
            p->caps.async = true; p->caps.events = true; p->caps.host_buffer = true;
        };
        i.init_backend = [](ggml_backend_dev_t, const char *) {
            static ggml_guid guid = {1};
            ggml_backend_t b = new ggml_backend{};
            b->guid = &guid;
            b->device = &dev;
            b->iface.get_name    = [](ggml_backend_t) { return "CUDA0"; };
            b->iface.free        = [](ggml_backend_t b) { delete b; };
            b->iface.synchronize = [](ggml_backend_t) {};
            return b;
        };
        i.get_buffer_type      = [](ggml_backend_dev_t) { return fake_buft(false); };
        i.get_host_buffer_type = [](ggml_backend_dev_t) { return fake_buft(true); };
        i.supports_op          = [](ggml_backend_dev_t, const ggml_tensor * op) {
            return ggml_backend_dev_supports_op(ggml_backend_dev_by_type(GGML_BACKEND_DEVICE_TYPE_CPU), op);
        };
        i.supports_buft = [](ggml_backend_dev_t, ggml_backend_buffer_type_t t) { return t == fake_buft(false); };
        i.offload_op    = [](ggml_backend_dev_t, const ggml_tensor * op) {
            const bool mm = op->op == GGML_OP_MUL_MAT;
            const int64_t n = op->op == GGML_OP_GET_ROWS ? 0 : mm ? op->ne[1] :
                op->op == GGML_OP_MUL_MAT_ID || op->op == GGML_OP_ROPE ? op->ne[2] : ggml_nrows(op);
            return n >= 32;
        };
        i.event_new         = [](ggml_backend_dev_t d) { return new ggml_backend_event{d, nullptr}; };
        i.event_free        = [](ggml_backend_dev_t, ggml_backend_event_t e) { delete e; };
        i.event_synchronize = [](ggml_backend_dev_t, ggml_backend_event_t) {};
    }
    return &dev;
}

int main(int argc, char ** argv) {
    llama_backend_init();
    auto mp = llama_model_default_params();
    mp.no_alloc  = true;
    mp.load_mode = LLAMA_LOAD_MODE_NONE;
    // -ngl 99 --cpu-moe -ot token_embd.weight=CPU
    ggml_backend_dev_t devs[] = { fake_dev(), nullptr };
    ggml_backend_buffer_type_t cpu = ggml_backend_cpu_buffer_type();
    static const llama_model_tensor_buft_override ot[] = {
        { "\\.ffn_(up|down|gate)_(ch|)exps\\.(weight|bias|scale)", cpu }, { "token_embd\\.weight", cpu }, { nullptr, nullptr } };
    mp.devices = devs;
    mp.n_gpu_layers = 99;
    mp.tensor_buft_overrides = ot;
    llama_model * model = llama_model_load_from_file(argv[1], mp);
    if (!model) { return 1; }
    const uint32_t ub = atoi(argv[2]);
    auto cp = llama_context_default_params();
    cp.n_ctx           = 131072;
    cp.n_batch         = 4096;
    cp.n_ubatch        = ub;
    cp.n_seq_max       = 1;
    cp.type_k          = GGML_TYPE_Q8_0;
    cp.type_v          = GGML_TYPE_Q8_0;
    cp.flash_attn_type = LLAMA_FLASH_ATTN_TYPE_ENABLED;
    cp.n_outputs_max   = 1;
    cp.moe_cache_size  = (size_t) (argc > 4 ? atoi(argv[4]) : 4096) << 20;
    llama_context * ctx = llama_init_from_model(model, cp);
    if (!ctx) { return 1; }

    auto mctx = llama_get_memory(ctx)->init_full();
    size_t sizes[8] = {0};
    ggml_cgraph * gf = ctx->graph_reserve(ub, 1, 1, mctx.get(), true, sizes);
    printf("ubatch=%u planned", ub);
    for (size_t i = 0; i < ctx->backend_ptrs.size(); ++i) {
        printf(" %s=%.1f", ggml_backend_name(ctx->backend_ptrs[i]), sizes[i]/1048576.0);
    }
    printf(" MiB nodes=%d splits=%d\n", ggml_graph_n_nodes(gf), ggml_backend_sched_get_n_splits(ctx->sched.get()));
    auto on_gpu = [&](ggml_tensor * t) {
        ggml_backend_t b = ggml_backend_sched_get_tensor_backend(ctx->sched.get(), t);
        return b && strncmp(ggml_backend_name(b), "CUDA", 4) == 0;
    };

    // Live set per node, to name the tensors that set the peak. Views count against their source.
    auto root = [](ggml_tensor * t) { while (t->view_src) { t = t->view_src; } return t; };
    auto owned = [](ggml_tensor * t) { return t->data == nullptr && t->buffer == nullptr && !t->view_src; };
    const int n = ggml_graph_n_nodes(gf);
    std::map<ggml_tensor *, int> last, first;
    for (int i = 0; i < n; ++i) {
        ggml_tensor * node = ggml_graph_node(gf, i);
        if (!on_gpu(node)) { continue; } // host inputs that GPU nodes read are counted: the scheduler copies them over
        for (int j = -1; j < GGML_MAX_SRC; ++j) {
            ggml_tensor * t = j < 0 ? node : node->src[j];
            if (!t) { continue; }
            t = root(t);
            if (!owned(t)) { continue; }
            if (!first.count(t)) { first[t] = (t->flags & GGML_TENSOR_FLAG_INPUT) ? 0 : i; }
            last[t] = (t->flags & GGML_TENSOR_FLAG_OUTPUT) ? n - 1 : i;
        }
    }
    std::vector<double> live(n, 0.0);
    for (auto & [t, f] : first) {
        for (int i = f; i <= last[t]; ++i) { live[i] += ggml_nbytes(t)/1048576.0; }
    }
    const int at = std::max_element(live.begin(), live.end()) - live.begin();
    ggml_tensor * node = ggml_graph_node(gf, at);
    printf("peak live=%.1f MiB at node %d %s '%s'\n", live[at], at, ggml_op_name(node->op), node->name);
    std::vector<std::pair<size_t, ggml_tensor *>> top;
    for (auto & [t, f] : first) {
        if (f <= at && at <= last[t]) { top.push_back({ggml_nbytes(t), t}); }
    }
    std::sort(top.rbegin(), top.rend());
    for (size_t i = 0; i < top.size() && i < (size_t) (argc > 3 ? atoi(argv[3]) : 8); ++i) {
        ggml_tensor * t = top[i].second;
        printf("  %8.1f MiB %-18s %-24s [%ld,%ld,%ld,%ld]\n", top[i].first/1048576.0, ggml_op_name(t->op), t->name,
                (long) t->ne[0], (long) t->ne[1], (long) t->ne[2], (long) t->ne[3]);
    }
    llama_free(ctx);
    llama_model_free(model);
}
