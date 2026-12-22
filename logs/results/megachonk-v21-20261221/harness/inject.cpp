// Real-tokenizer check: whole-prompt tokenization (default) vs per-part (--no-chat-input-special). Vocab only, CPU.
#include "chat.h"
#include "common.h"
#include "llama.h"
#include <cstdio>
#include <fstream>
#include <nlohmann/json.hpp>
#include <sstream>
using json = nlohmann::ordered_json;
static std::string slurp(const char * p) { std::ifstream f(p); std::stringstream s; s << f.rdbuf(); return s.str(); }
int main(int argc, char ** argv) {
    llama_log_set([](ggml_log_level l, const char * t, void *) { if (l == GGML_LOG_LEVEL_ERROR) fputs(t, stderr); }, nullptr);
    auto mp = llama_model_default_params(); mp.vocab_only = true; mp.n_gpu_layers = 0;
    llama_model * model = llama_model_load_from_file(argv[1], mp);
    if (!model) return 1;
    const llama_vocab * vocab = llama_model_get_vocab(model);
    auto tmpls = common_chat_templates_init(model, slurp(argv[2]));
    const json cases = json::parse(slurp(argv[3]));
    for (const auto & c : cases) {
        common_chat_templates_inputs in;
        in.messages = common_chat_msgs_parse_oaicompat(common_json::parse(c.at("messages").dump()));
        if (c.contains("tools")) in.tools = common_chat_tools_parse_oaicompat(common_json::parse(c.at("tools").dump()));
        if (c.contains("json_schema")) in.json_schema = c.at("json_schema").dump();
        in.use_jinja = true; in.add_generation_prompt = true;
        auto p = common_chat_templates_apply(tmpls.get(), in);
        auto whole = common_tokenize(vocab, p.prompt.str(), false, true);
        llama_tokens parts;
        for (const auto & part : p.prompt.parts) { auto t = common_tokenize(vocab, part.text, false, !part.is_input()); parts.insert(parts.end(), t.begin(), t.end()); }
        auto ctl = [&](const llama_tokens & v) { int n = 0; for (auto t : v) n += (llama_vocab_get_attr(vocab, t) & LLAMA_TOKEN_ATTR_CONTROL) != 0; return n; };
        std::string back; for (auto t : parts) back += common_token_to_piece(vocab, t, true);
        size_t d = 0; while (d < whole.size() && d < parts.size() && whole[d] == parts[d]) d++;
        printf("%-22s whole=%zu(ctl %d) parts=%zu(ctl %d) same=%d text_ok=%d", c.at("name").get<std::string>().c_str(), whole.size(), ctl(whole), parts.size(), ctl(parts), whole == parts, back == p.prompt.str());
        if (whole != parts) { printf(" | first diff @%zu: whole", d); for (size_t i = d; i < d + 5 && i < whole.size(); i++) printf(" <%s>", common_token_to_piece(vocab, whole[i], true).c_str()); printf(" parts"); for (size_t i = d; i < d + 5 && i < parts.size(); i++) printf(" <%s>", common_token_to_piece(vocab, parts[i], true).c_str()); }
        printf("\n");
    }
    llama_model_free(model);
}
