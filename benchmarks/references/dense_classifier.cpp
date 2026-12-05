// LibTorch baselines for the dense and convolutional classifiers.
#include <torch/torch.h>

#ifdef TEZZ_REFERENCE_CUDA
#include <c10/cuda/CUDACachingAllocator.h>
#endif
#include <torch/version.h>
#include <ATen/Context.h>
#include <ATen/Parallel.h>
#include <array>
#include <charconv>
#include <chrono>
#include <cstdint>
#include <future>
#include <iomanip>
#include <iostream>
#include <memory>
#include <string_view>
#include <vector>

namespace {
using Clock = std::chrono::steady_clock;
constexpr int max_steps = 48;
constexpr int validation_fold = 1000;

#ifdef TEZZ_REFERENCE_CNN
constexpr const char* benchmark_name = "cnn_classifier";
constexpr int batch_size = 16;
constexpr float target_loss = 0.05f;
constexpr double learning_rate = 0.25;
#else
constexpr const char* benchmark_name = "dense_classifier";
constexpr int batch_size = 32;
constexpr float target_loss = 0.2f;
constexpr double learning_rate = 0.5;
#endif

using Parameters = std::array<torch::Tensor, 4>;

struct Batch {
    torch::Tensor inputs;
    torch::Tensor labels;
};

struct Validation {
    std::int64_t correct = 0;
    float loss = 0;

    bool meets_target() const {
        return correct == batch_size && loss >= 0 && loss <= target_loss;
    }
};

int next_sample(int& seed) {
    seed = (seed * 25173 + 13849) & 65535;
    return (seed >> 8) - 128;
}

torch::Tensor weight(at::IntArrayRef shape, int& seed) {
    auto result = torch::empty(shape, torch::kFloat32);
    auto* flat = result.data_ptr<float>();
    for (std::int64_t i = 0; i < result.numel(); ++i) {
        flat[i] = next_sample(seed) / 512.0f;
    }
    return result.set_requires_grad(true);
}

torch::Tensor bias(int size) {
    return torch::zeros({size}, torch::kFloat32).set_requires_grad(true);
}

#ifdef TEZZ_REFERENCE_CNN
Parameters initial_parameters() {
    int seed = 913;
    return {weight({4, 1, 3, 3}, seed), bias(4), weight({64, 4}, seed), bias(4)};
}

Batch make_batch(int fold) {
    auto inputs = torch::empty({batch_size, 1, 8, 8}, torch::kFloat32);
    auto labels = torch::zeros({batch_size, 4}, torch::kFloat32);
    auto images = inputs.accessor<float, 4>();
    auto targets = labels.accessor<float, 2>();
    int seed = (101 + fold * 239) & 65535;
    for (int sample = 0; sample < batch_size; ++sample) {
        int label = (sample + fold * 3) % 4;
        int stroke = 1 + 4 * (label % 2) + (sample / 4 + fold) % 2;
        targets[sample][label] = 1;
        for (int y = 0; y < 8; ++y) {
            for (int x = 0; x < 8; ++x) {
                int axis = label < 2 ? x : y;
                float pixel = next_sample(seed) / 256.0f;
                if (stroke <= axis && axis < stroke + 2) pixel += 1.5f;
                images[sample][0][y][x] = pixel;
            }
        }
    }
    return {inputs, labels};
}

torch::Tensor forward(const Parameters& parameters, const torch::Tensor& inputs) {
    namespace F = torch::nn::functional;
    auto conv = F::conv2d(inputs, parameters[0], F::Conv2dFuncOptions().bias(parameters[1]).padding(1));
    auto pooled = F::max_pool2d(conv.relu(), F::MaxPool2dFuncOptions(2).stride(2));
    return torch::addmm(parameters[3], pooled.flatten(1), parameters[2]);
}
#else
Parameters initial_parameters() {
    int seed = 913;
    return {weight({8, 16}, seed), bias(16), weight({16, 4}, seed), bias(4)};
}

Batch make_batch(int fold) {
    auto inputs = torch::empty({batch_size, 8}, torch::kFloat32);
    auto labels = torch::zeros({batch_size, 4}, torch::kFloat32);
    auto x = inputs.accessor<float, 2>();
    auto y = labels.accessor<float, 2>();
    int seed = (101 + fold * 239) & 65535;
    for (int row = 0; row < batch_size; ++row) {
        int label = (row + fold * 3) % 4;
        y[row][label] = 1;
        for (int col = 0; col < 8; ++col) {
            x[row][col] = next_sample(seed) / 128.0f + (col % 4 == label ? 1.75f : 0);
        }
    }
    return {inputs, labels};
}

torch::Tensor forward(const Parameters& parameters, const torch::Tensor& inputs) {
    auto hidden = torch::relu(torch::addmm(parameters[1], inputs, parameters[0]));
    return torch::addmm(parameters[3], hidden, parameters[2]);
}
#endif

Validation evaluate(const Parameters& parameters, const Batch& batch) {
    torch::NoGradGuard no_grad;
    auto logits = forward(parameters, batch.inputs);
    auto loss = torch::nn::functional::cross_entropy(logits, batch.labels).item<float>();
    auto correct = (logits.argmax(1) == batch.labels.argmax(1)).sum().item<std::int64_t>();
    return {correct, loss};
}

Batch slice(const Batch& batch, int first, int end) {
    return {batch.inputs.slice(0, first, end), batch.labels.slice(0, first, end)};
}

void backward(const Parameters& parameters, const Batch& batch, double fraction = 1) {
    auto loss = torch::nn::functional::cross_entropy(forward(parameters, batch.inputs), batch.labels);
    if (fraction != 1) loss = loss * fraction;
    loss.backward();
}

std::int64_t elapsed_ns(Clock::time_point start) {
    return std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now() - start).count();
}
}

int main(int argc, char** argv) {
    bool cuda = false;
    int cpu_samples = 0;
    if (argc != 1) {
        if ((argc != 3 && argc != 5) || std::string_view(argv[1]) != "--device") return 1;
        auto option = std::string_view(argv[2]);
        if (option != "cpu" && option != "cuda") return 1;
        cuda = option == "cuda";
        if (argc == 5) {
            if (!cuda || std::string_view(argv[3]) != "--cpu-samples") return 1;
            auto text = std::string_view(argv[4]);
            auto parsed = std::from_chars(text.data(), text.data() + text.size(), cpu_samples);
            if (parsed.ec != std::errc{} || parsed.ptr != text.data() + text.size() ||
                cpu_samples < 1 || cpu_samples >= batch_size) return 1;
        }
    }
    if (cuda && !torch::cuda::is_available()) {
        std::cerr << "--device cuda requires a CUDA-enabled LibTorch build and an available GPU\n";
        return 1;
    }
    const torch::Device device = cuda ? torch::Device(torch::kCUDA, 0) : torch::Device(torch::kCPU);
    torch::set_num_threads(1);
    torch::set_num_interop_threads(1);
    if (cuda) {
        at::globalContext().setAllowTF32CuBLAS(false);
        at::globalContext().setAllowTF32CuDNN(false);
    }
    auto parameters = initial_parameters();
    if (cuda) {
        for (auto& parameter : parameters)
            parameter = parameter.detach().to(device).set_requires_grad(true);
    }
    std::vector<torch::Tensor> trainable(parameters.begin(), parameters.end());
    torch::optim::SGD optimizer(trainable, torch::optim::SGDOptions(learning_rate));
    auto validation = make_batch(validation_fold);
    if (cuda) validation = {validation.inputs.to(device), validation.labels.to(device)};
    auto initial = evaluate(parameters, validation);
    if (!(initial.loss > target_loss)) return 2;

    int reached = 0;
    Validation result;
    std::array<std::int64_t, max_steps> steps{};
    std::array<std::int64_t, max_steps> uploads{};
    std::array<std::int64_t, max_steps> reductions{};
    Parameters replica;
    if (cpu_samples) replica = initial_parameters();
    auto target_start = Clock::now();
    for (int i = 0; i < max_steps; ++i) {
        auto start = Clock::now();
        auto batch = make_batch(i);
        optimizer.zero_grad();
        std::future<void> pending;
        if (cpu_samples) {
            {
                torch::NoGradGuard no_grad;
                for (std::size_t index = 0; index < replica.size(); ++index) {
                    replica[index].copy_(parameters[index]);
                    replica[index].mutable_grad() = at::Tensor{};
                }
            }
            auto cpu_batch = slice(batch, 0, cpu_samples);
            auto task = std::make_shared<std::packaged_task<void()>>([&replica, cpu_batch, cpu_samples] {
                backward(replica, cpu_batch, double(cpu_samples) / batch_size);
            });
            pending = task->get_future();
            at::launch([task] { (*task)(); });
            batch = slice(batch, cpu_samples, batch_size);
        }
        try {
            if (cuda) {
                auto upload = Clock::now();
                batch = {batch.inputs.to(device), batch.labels.to(device)};
                uploads[i] = elapsed_ns(upload);
            }
            backward(parameters, batch, double(batch_size - cpu_samples) / batch_size);
        } catch (...) {
            if (pending.valid()) pending.wait();
            throw;
        }
        if (cpu_samples) {
            auto reduce_start = Clock::now();
            pending.get();
            for (std::size_t index = 0; index < replica.size(); ++index)
                parameters[index].mutable_grad().add_(replica[index].grad().to(device));
            torch::cuda::synchronize();
            reductions[i] = elapsed_ns(reduce_start);
        }
        optimizer.step();
        if (cuda) torch::cuda::synchronize();
        steps[i] = elapsed_ns(start);
        result = evaluate(parameters, validation);
        if (result.meets_target()) {
            reached = i + 1;
            break;
        }
    }
    auto target_ns = elapsed_ns(target_start);
    if (!reached) return 3;
    std::cout << benchmark_name << ' ' << reached << ' ' << result.correct << ' ' << batch_size
              << "\nlibtorch_version " << TORCH_VERSION
              << "\nplacement_cuda " << cuda << std::fixed << std::setprecision(8)
              << "\ncpu_samples " << (cuda ? cpu_samples : batch_size)
              << "\ncuda_samples " << (cuda ? batch_size - cpu_samples : 0)
              << "\ninitial_validation_loss " << initial.loss
              << "\nvalidation_loss " << result.loss
              << "\ntime_to_target_ns " << target_ns << '\n';
    for (int i = 0; i < reached; ++i) {
        std::cout << "step_ns " << steps[i] << '\n';
    }
    if (cpu_samples)
        for (int i = 0; i < reached; ++i) std::cout << "gradient_join_ns " << reductions[i] << '\n';
    if (cuda) {
#ifdef TEZZ_REFERENCE_CUDA
        const auto memory = c10::cuda::CUDACachingAllocator::getDeviceStats(0);
        std::cout << "peak_framework_allocated_bytes " << memory.allocated_bytes[0].peak << '\n'
                  << "peak_framework_reserved_bytes " << memory.reserved_bytes[0].peak << '\n';
#endif
        for (int i = 0; i < reached; ++i) std::cout << "batch_upload_ns " << uploads[i] << '\n';
    }
    for (int i = 0; i < 8; ++i) {
        auto start = Clock::now();
        auto measured = evaluate(parameters, validation);
        auto duration = elapsed_ns(start);
        if (!measured.meets_target()) return 4;
        std::cout << "validation_ns " << duration << '\n';
    }
}
