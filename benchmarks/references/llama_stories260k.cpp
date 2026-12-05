#include <llama.h>
#include <ggml-backend.h>

#include <algorithm>
#include <chrono>
#include <charconv>
#include <cstdlib>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <iterator>
#include <memory>
#include <string>
#include <string_view>
#include <vector>

using Clock = std::chrono::steady_clock;

static auto elapsed_ns(Clock::time_point start) {
    return std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now() - start).count();
}

static bool parse_id(std::string_view text, int& id) {
    const auto end = text.data() + text.size();
    const auto parsed = std::from_chars(text.data(), end, id);
    return parsed.ec == std::errc{} && parsed.ptr == end && id >= 0;
}

int main(int argc, char** argv) {
    const bool tokenize_special = argc == 4 && std::string_view(argv[2]) == "--tokenize-special-text";
    const bool tokenize = tokenize_special || (argc == 4 && std::string_view(argv[2]) == "--tokenize-text");
    bool cuda = false, inspect = false, token_file = false;
    int first_id = 0, second_id = 0;
    int context_size = 128, prefill_width = 1, output = 0;
    auto usage = [] {
        std::cerr << "usage: llama_stories260k MODEL OUTPUT_COUNT PROMPT [--cuda] [--logits ID ID]\n"
                  << "       add --token-file to read decimal prompt IDs from PROMPT\n"
                  << "       add --context N and --prefill N to set context and prefill batch size\n"
                  << "       llama_stories260k MODEL --tokenize-text|--tokenize-special-text UTF8_FILE\n";
        return 1;
    };
    if (argc < 4) return usage();
    for (int i = 4; i < argc; ++i) {
        const std::string_view flag(argv[i]);
        if (flag == "--cuda") cuda = true;
        else if (flag == "--token-file") token_file = true;
        else if (flag == "--logits" && i + 2 < argc) {
            inspect = parse_id(argv[i + 1], first_id) && parse_id(argv[i + 2], second_id);
            if (!inspect) return usage();
            i += 2;
        } else if ((flag == "--context" || flag == "--prefill") && i + 1 < argc) {
            int& value = flag == "--context" ? context_size : prefill_width;
            if (!parse_id(argv[++i], value) || value < 1 || value > 32768) return usage();
        } else return usage();
    }
    if (!tokenize && (!parse_id(argv[2], output) || output < 1 || output >= context_size || prefill_width > context_size)) return usage();
    llama_log_set([](enum ggml_log_level level, const char* text, void*) {
        if (level >= GGML_LOG_LEVEL_WARN) std::cerr << text;
    }, nullptr);
    auto load_start = Clock::now();
    llama_backend_init();
    ggml_backend_dev_t devices[] = {nullptr, nullptr};
    if (cuda) {
        devices[0] = ggml_backend_dev_by_type(GGML_BACKEND_DEVICE_TYPE_GPU);
        if (!devices[0]) {
            std::cerr << "--cuda requires a GPU-enabled llama.cpp build and device\n";
            return 2;
        }
    }
    auto model_params = llama_model_default_params();
    model_params.devices = devices;
    model_params.n_gpu_layers = cuda ? 999 : 0;
    model_params.load_mode = LLAMA_LOAD_MODE_NONE;
    model_params.vocab_only = tokenize;
    std::unique_ptr<llama_model, decltype(&llama_model_free)> model(
        llama_model_load_from_file(argv[1], model_params), llama_model_free);
    if (!model) return 2;
    const llama_vocab* vocab = llama_model_get_vocab(model.get());
    if (inspect && (first_id >= llama_vocab_n_tokens(vocab) || second_id >= llama_vocab_n_tokens(vocab))) return 3;
    if (tokenize) {
        std::ifstream file(argv[3], std::ios::binary);
        if (!file) return 1;
        const std::string input((std::istreambuf_iterator<char>(file)), {});
        if (input.size() > 16384) return 1;
        std::vector<llama_token> tokens(input.size() + 2);
        int count = llama_tokenize(vocab, input.data(), input.size(), tokens.data(), tokens.size(), true, tokenize_special);
        if (count < 0) return 3;
        std::cout << count << '\n';
        for (int i = 0; i < count; ++i) std::cout << tokens[i] << '\n';
        return 0;
    }
    std::vector<llama_token> ids;
    if (token_file) {
        std::ifstream file(argv[3]);
        if (!file) return 3;
        std::string text;
        while (file >> text) {
            int token = 0;
            if (!parse_id(text, token) || token >= llama_vocab_n_tokens(vocab) || ids.size() >= static_cast<size_t>(context_size)) return 3;
            ids.push_back(token);
        }
        if (!file.eof()) return 3;
    } else {
        const std::string_view prompt(argv[3]);
        ids.resize(context_size);
        const int size = llama_tokenize(vocab, prompt.data(), prompt.size(), ids.data(), ids.size(), true, false);
        if (size < 1) return 3;
        ids.resize(size);
    }
    const int count = static_cast<int>(ids.size());
    if (count < 1 || count + output > context_size) return 3;
    auto params = llama_context_default_params();
    params.n_ctx = context_size;
    params.n_batch = prefill_width;
    params.n_ubatch = prefill_width;
    params.n_threads = 1;
    params.n_threads_batch = 1;
    params.type_k = GGML_TYPE_F32;
    params.type_v = GGML_TYPE_F32;
    params.flash_attn_type = LLAMA_FLASH_ATTN_TYPE_DISABLED;
    std::unique_ptr<llama_context, decltype(&llama_free)> context(
        llama_init_from_model(model.get(), params), llama_free);
    std::unique_ptr<llama_sampler, decltype(&llama_sampler_free)> sampler(
        llama_sampler_init_greedy(), llama_sampler_free);
    if (!context || !sampler) return 4;
    auto loaded = elapsed_ns(load_start);
    std::vector<llama_token> generated(output);
    std::vector<long long> times(output);
    auto record_logits = [&](long step) {
        if (inspect) {
            const float* scores = llama_get_logits_ith(context.get(), -1);
            if (!scores) return false;
            std::cout << "logits " << step << ' ' << std::setprecision(9)
                      << scores[first_id] << ' ' << scores[second_id] << '\n';
        }
        return true;
    };
    auto start = Clock::now();
    std::vector<int8_t> logits(prefill_width, 0);
    for (int i = 0; i < count; i += prefill_width) {
        const int width = std::min(prefill_width, count - i);
        if (i + width == count) logits[width - 1] = 1;
        auto batch = llama_batch_get_one(&ids[i], width);
        batch.logits = logits.data();
        if (llama_decode(context.get(), batch) != 0) return 5;
    }
    if (cuda) llama_synchronize(context.get());
    auto prefill = elapsed_ns(start);
    if (!record_logits(1)) return 5;
    generated[0] = llama_sampler_sample(sampler.get(), context.get(), -1);
    auto first = elapsed_ns(start);
    for (long i = 1; i < output; ++i) {
        auto tick = Clock::now();
        if (llama_decode(context.get(), llama_batch_get_one(&generated[i - 1], 1)) != 0) return 5;
        if (!record_logits(i + 1)) return 5;
        generated[i] = llama_sampler_sample(sampler.get(), context.get(), -1);
        times[i] = elapsed_ns(tick);
    }
    std::cout << "model_init_ns " << loaded << '\n' << "prefill_ns " << prefill << '\n'
              << "first_token_ns " << first << '\n';
    for (auto id : ids) std::cout << "prompt_token " << id << '\n';
    for (long i = 0; i < output; ++i) {
        std::cout << "token " << generated[i] << '\n';
        if (i > 0) std::cout << "decode_ns " << times[i] << '\n';
    }
}
