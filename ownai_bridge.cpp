#include "llama.h"
#include <algorithm>
#include <cstring>
#include <string>
#include <vector>

static llama_model * g_model = nullptr;
static llama_context * g_ctx = nullptr;
static llama_sampler * g_sampler = nullptr;
static std::string g_error;
static std::string g_reply;

extern "C" {

const char * ownai_last_error() { return g_error.c_str(); }

int ownai_load_model(const char * path, int context_size, int threads) {
    g_error.clear();
    if (!path || !*path) { g_error = "Model path is empty."; return 0; }
    if (g_sampler) { llama_sampler_free(g_sampler); g_sampler = nullptr; }
    if (g_ctx) { llama_free(g_ctx); g_ctx = nullptr; }
    if (g_model) { llama_model_free(g_model); g_model = nullptr; }

    llama_backend_init();
    auto mp = llama_model_default_params();
    mp.n_gpu_layers = 0;
    g_model = llama_model_load_from_file(path, mp);
    if (!g_model) { g_error = "Could not load GGUF model. Check file access and available RAM."; return 0; }

    auto cp = llama_context_default_params();
    cp.n_ctx = (uint32_t) std::max(512, std::min(context_size, 4096));
    cp.n_batch = 512;
    cp.n_ubatch = 512;
    cp.n_threads = std::max(2, threads);
    cp.n_threads_batch = std::max(2, threads);
    g_ctx = llama_init_from_model(g_model, cp);
    if (!g_ctx) {
        llama_model_free(g_model); g_model = nullptr;
        g_error = "Could not create inference context. This phone may not have enough free RAM.";
        return 0;
    }
    return 1;
}

const char * ownai_generate(const char * user_text, int max_tokens) {
    g_error.clear();
    g_reply.clear();
    if (!g_model || !g_ctx) { g_error = "Load a GGUF model first."; return nullptr; }
    if (!user_text) { g_error = "Message is empty."; return nullptr; }

    // Each call receives a complete ChatML conversation from Python.
    // Clear the previous KV cache so unrelated chats cannot contaminate this turn.
    llama_memory_clear(llama_get_memory(g_ctx), true);
    std::string prompt = user_text;
    if (prompt.find("<|im_start|>assistant") == std::string::npos) {
        prompt += "\n<|im_start|>assistant\n";
    }

    const llama_vocab * vocab = llama_model_get_vocab(g_model);
    std::vector<llama_token> tokens(std::max<size_t>(prompt.size() + 16, 2048));
    int32_t n = llama_tokenize(vocab, prompt.c_str(), (int32_t)prompt.size(),
                               tokens.data(), (int32_t)tokens.size(), true, true);
    if (n < 0) {
        tokens.resize((size_t)(-n) + 8);
        n = llama_tokenize(vocab, prompt.c_str(), (int32_t)prompt.size(),
                           tokens.data(), (int32_t)tokens.size(), true, true);
    }
    if (n <= 0) { g_error = "Could not tokenize the prompt."; return nullptr; }
    tokens.resize((size_t)n);

    // Keep prompt inside the configured context window.
    const int32_t max_prompt = (int32_t)llama_n_ctx(g_ctx) - std::max(64, max_tokens);
    if ((int32_t)tokens.size() > max_prompt) {
        tokens.erase(tokens.begin(), tokens.end() - max_prompt);
    }
    for (size_t offset = 0; offset < tokens.size();) {
        int32_t count = (int32_t)std::min<size_t>(512, tokens.size() - offset);
        llama_batch batch = llama_batch_get_one(tokens.data() + offset, count);
        if (llama_decode(g_ctx, batch) != 0) {
            g_error = "Prompt evaluation failed. Try a shorter message or restart the chat.";
            return nullptr;
        }
        offset += (size_t)count;
    }

    auto sp = llama_sampler_chain_default_params();
    g_sampler = llama_sampler_chain_init(sp);
    llama_sampler_chain_add(g_sampler, llama_sampler_init_temp(0.7f));
    llama_sampler_chain_add(g_sampler, llama_sampler_init_top_p(0.9f, 1));
    llama_sampler_chain_add(g_sampler, llama_sampler_init_dist(LLAMA_DEFAULT_SEED));

    int limit = std::max(1, std::min(max_tokens, 512));
    char piece[4096];
    for (int i = 0; i < limit; ++i) {
        llama_token token = llama_sampler_sample(g_sampler, g_ctx, -1);
        llama_sampler_accept(g_sampler, token);
        if (llama_vocab_is_eog(vocab, token)) break;
        int32_t bytes = llama_token_to_piece(vocab, token, piece, sizeof(piece), 0, false);
        if (bytes > 0) g_reply.append(piece, (size_t)bytes);
        llama_batch batch = llama_batch_get_one(&token, 1);
        if (llama_decode(g_ctx, batch) != 0) break;
    }
    llama_sampler_free(g_sampler);
    g_sampler = nullptr;
    if (g_reply.empty() && g_error.empty()) g_error = "The model returned an empty response.";
    return g_error.empty() ? g_reply.c_str() : nullptr;
}

void ownai_unload_model() {
    if (g_sampler) { llama_sampler_free(g_sampler); g_sampler = nullptr; }
    if (g_ctx) { llama_free(g_ctx); g_ctx = nullptr; }
    if (g_model) { llama_model_free(g_model); g_model = nullptr; }
}

}
