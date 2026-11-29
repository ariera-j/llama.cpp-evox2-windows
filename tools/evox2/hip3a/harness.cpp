#include "../../../ggml/src/ggml-cuda/getrows.cuh"
#include "ggml-alloc.h"
#include "ggml-backend-impl.h"
#include "ggml-cpp.h"
#include "ggml-cuda.h"

#include <algorithm>
#include <cstdio>
#include <cstring>
#include <vector>

namespace {
enum route { DIRECT, INDEX_CPU, INDEX_PIN, META, BUFFERS, OUTPUT_PIN };

struct test_case {
    const char * id;
    route mode;
    int k, rows, pitch, weight_prefix, count, index_prefix;
};

constexpr test_case cases[] = {
#define CASE(id, mode, ...) {id, mode, __VA_ARGS__},
#include "cases.inc"
#undef CASE
};

struct guarded_tensor {
    ggml_tensor * tensor;
    ggml_backend_buffer_type_t type;
    size_t guard, bytes;
    ggml_backend_buffer_ptr buffer;

    guarded_tensor(ggml_tensor * t, ggml_backend_buffer_type_t buft) :
        tensor(t), type(buft), guard(ggml_backend_buft_get_alignment(type)),
        bytes(ggml_backend_buft_get_alloc_size(type, tensor)),
        buffer(ggml_backend_buft_alloc_buffer(type, guard + bytes + guard)) {
        GGML_ASSERT(buffer && ggml_backend_buffer_get_type(buffer.get()) == type);
        ggml_backend_buffer_clear(buffer.get(), 0xa5);
        auto base = static_cast<uint8_t *>(ggml_backend_buffer_get_base(buffer.get()));
        GGML_ASSERT(ggml_backend_tensor_alloc(buffer.get(), tensor, base + guard) == GGML_STATUS_SUCCESS);
    }

    void check_guards() const {
        const auto data = static_cast<const uint8_t *>(tensor->data);
        std::vector<uint8_t> check(guard);
        for (const auto * addr : {data - guard, data + bytes}) {
            if (ggml_backend_buft_is_host(type)) {
                std::memcpy(check.data(), addr, guard);
            } else {
                CUDA_CHECK(hipMemcpy(check.data(), addr, guard, hipMemcpyDeviceToHost));
            }
            GGML_ASSERT(std::all_of(check.begin(), check.end(), [](uint8_t v) { return v == 0xa5; }));
        }
    }
};

void expect_bytes(const ggml_tensor * tensor, const void * expected, size_t n) {
    GGML_ASSERT(ggml_nbytes(tensor) == n);
    std::vector<uint8_t> bytes(n);
    ggml_backend_tensor_get(tensor, bytes.data(), 0, n);
    GGML_ASSERT(std::memcmp(bytes.data(), expected, n) == 0);
}

void check_no_dispatch() {
    GGML_ASSERT(fp3_test_get_rows_calls == 0 && fp3_test_get_rows_launches == 0);
}

void check_metadata(ggml_backend_dev_t dev, const ggml_tensor * op) {
    ggml_tensor dst = *op, w = *op->src[0], ids = *op->src[1], parent = *w.view_src;
    dst.src[0] = &w;
    dst.src[1] = &ids;
    w.view_src = &parent;

    auto rejects = [&]() {
        GGML_ASSERT(!ggml_backend_dev_supports_op(dev, &dst));
        GGML_ASSERT(!ggml_hip_fp3_get_rows_supported(&dst, 0, true));
        dst = *op;
        dst.src[0] = &w;
        dst.src[1] = &ids;
        w = *op->src[0];
        w.view_src = &parent;
        ids = *op->src[1];
    };
    // Keep shape and storage coherent for the aligned-width negatives.
    for (const int k : {31, 159, 64, 288}) {
        ggml_tensor weight = parent;
        weight.ne[0] = dst.ne[0] = k;
        weight.nb[1] = size_t((k + 31)/32)*14;
        weight.nb[2] = weight.nb[3] = weight.nb[1]*weight.ne[1];
        dst.nb[1] = 4u*k;
        dst.nb[2] = dst.nb[3] = dst.nb[1]*dst.ne[1];
        dst.src[0] = &weight;
        rejects();
    }

    w.nb[0] = 15; rejects();
    w.nb[1] = 69; rejects();
    std::swap(w.ne[0], w.ne[1]); std::swap(w.nb[0], w.nb[1]); rejects();
    w.nb[0] *= 2; rejects(); // Intra-row step over one block.
    w.view_offs++; rejects(); // Inside a packed block.
    w.view_offs += 14; rejects(); // Full-width view would cross a parent row boundary.
    w.view_offs = parent.nb[1] + 70; rejects(); // Starts in row padding.
    w.view_offs = SIZE_MAX; rejects();
    w.view_offs += parent.nb[1]; rejects(); // Final row would extend past the parent.
    ids.type = GGML_TYPE_I64; rejects();
    ids.nb[0] = 8; rejects();
    dst.type = GGML_TYPE_F16; rejects();
    ids.ne[1] = 2; rejects();
    ids.ne[2] = 2; rejects();
    ids.ne[0] = dst.ne[1] = UINT32_MAX / CUDA_GET_ROWS_BLOCK_SIZE + 1; rejects();
    w.ne[1] = int64_t(INT32_MAX) + 1; rejects();
    w.nb[1] = SIZE_MAX; rejects();
    ids.view_offs++; rejects();
    dst.nb[1] += 4; rejects();
    dst.ne[0]--; rejects();
    w.ne[1] = 0; rejects();
    check_no_dispatch();
}

void check_buffers(ggml_backend_dev_t dev, const ggml_tensor * op, ggml_backend_buffer_type_t device) {
    ggml_tensor dst = *op, w = *op->src[0], root = *w.view_src, ids = *op->src[1], index_root = *ids.view_src;
    dst.src[0] = &w;
    dst.src[1] = &ids;
    w.view_src = &root;
    ids.view_src = &index_root;

    const auto host = ggml_backend_cuda_host_buffer_type();
    const auto cpu = ggml_backend_cpu_buffer_type();
    for (auto type : {cpu, host}) {
        ggml_backend_buffer_ptr buf(ggml_backend_buft_alloc_buffer(type, ggml_nbytes(&root)));
        GGML_ASSERT(buf && ggml_backend_buffer_get_type(buf.get()) == type);
        root.buffer = buf.get();
        root.data = ggml_backend_buffer_get_base(buf.get());
        w.data = static_cast<uint8_t *>(root.data) + w.view_offs;
        GGML_ASSERT(!ggml_backend_dev_supports_op(dev, &dst));
        GGML_ASSERT(!ggml_hip_fp3_get_rows_supported(&dst, 0, true));
        GGML_ASSERT(w.buffer == nullptr); // Placement came from the storage parent.
        dst.src[0] = &root;
        GGML_ASSERT(!ggml_backend_dev_supports_op(dev, &dst));
        GGML_ASSERT(!ggml_hip_fp3_get_rows_supported(&dst, 0, true));
        dst.src[0] = &w;
    }
    root = *op->src[0]->view_src;
    w.data = nullptr;
    // ROCm0-only: model unavailable buffer types by identity without allocating a peer or split buffer.
    ggml_backend_buffer_type foreign[2]{};
    foreign[0].iface.get_name = [](ggml_backend_buffer_type_t) { return "mock-peer"; };
    foreign[1].iface.get_name = [](ggml_backend_buffer_type_t) { return "mock-split"; };
    for (auto & type : foreign) {
        ggml_backend_buffer_ptr buf(ggml_backend_buft_alloc_buffer(&type, 0));
        root.buffer = buf.get();
        GGML_ASSERT(!ggml_backend_dev_supports_op(dev, &dst));
        GGML_ASSERT(!ggml_hip_fp3_get_rows_supported(&dst, 0, true));
    }
    root.buffer = nullptr;
    GGML_ASSERT(!ggml_hip_fp3_get_rows_supported(&dst, 1, false));

    {
        ggml_backend_buffer_ptr dummy(ggml_backend_buft_alloc_buffer(device, 0));
        root.buffer = dummy.get();
        GGML_ASSERT(ggml_backend_dev_supports_op(dev, &dst));
        GGML_ASSERT(!ggml_hip_fp3_get_rows_supported(&dst, 0, true));
        dst.src[0] = &root; // Loader attaches the dummy to an ordinary weight tensor.
        GGML_ASSERT(ggml_backend_dev_supports_op(dev, &dst));
        GGML_ASSERT(!ggml_hip_fp3_get_rows_supported(&dst, 0, true));
        dst.src[0] = &w;
        root.buffer = nullptr;
    }

    guarded_tensor weights(&root, device), indices(&index_root, device), result(&dst, device);
    GGML_ASSERT(ggml_backend_view_init(&w) == GGML_STATUS_SUCCESS && ggml_backend_view_init(&ids) == GGML_STATUS_SUCCESS);
    auto expect = [&](const ggml_tensor & candidate, bool supported) {
        GGML_ASSERT(ggml_backend_dev_supports_op(dev, &candidate) == supported);
        GGML_ASSERT(ggml_hip_fp3_get_rows_supported(&candidate, 0, true) == supported);
    };
    expect(dst, true);

    // These addresses are metadata only. Keep the view address tied to its parent.
    auto address = [](ggml_backend_buffer_t buffer, size_t offset) -> void * {
        const uintptr_t base = uintptr_t(ggml_backend_buffer_get_base(buffer));
        GGML_ASSERT(offset <= ggml_backend_buffer_get_size(buffer) && offset <= UINTPTR_MAX - base);
        return reinterpret_cast<void *>(base + offset);
    };
    auto check_end = [&](const ggml_tensor & parent, const ggml_tensor & view, bool is_weight) {
        ggml_tensor end_root = parent, end_view = view, candidate = dst;
        ggml_backend_buffer limit = *parent.buffer;
        const size_t span = ggml_nbytes(&parent);
        GGML_ASSERT(limit.size > span);
        size_t offset = limit.size - span;
        if (!is_weight) {
            // Shrink only the descriptor so the I32 address stays aligned in both probes.
            offset -= offset % sizeof(int32_t);
            limit.size = offset + span;
        }
        GGML_ASSERT(view.view_offs < span);
        end_root.data = address(parent.buffer, offset);
        end_view.data = address(parent.buffer, offset + view.view_offs);
        end_root.buffer = end_view.buffer = &limit;
        end_view.view_src = &end_root;
        candidate.src[is_weight ? 0 : 1] = &end_view;
        expect(candidate, true);
        --limit.size; // Same addresses and shape, final byte now exceeds the declared allocation.
        expect(candidate, false);
        ++limit.size;
        expect(candidate, true);
        expect(dst, true);
    };
    check_end(root, w, true);
    check_end(index_root, ids, false);

    {
        ggml_tensor candidate = dst, view = ids, nested_root = index_root;
        candidate.src[1] = &view;
        view.data = address(ids.buffer, indices.guard + ids.view_offs + 1);
        expect(candidate, false);
        view = ids;
        expect(candidate, true);
        view.buffer = weights.buffer.get();
        expect(candidate, false);
        view = ids;
        expect(candidate, true);
        view.view_src = &nested_root;
        nested_root.view_src = &index_root;
        expect(candidate, false);
        view = ids;
        expect(candidate, true);

        ggml_backend_buffer limit = *dst.buffer;
        candidate.buffer = &limit;
        limit.size = result.guard + ggml_nbytes(&dst);
        expect(candidate, true);
        --limit.size;
        expect(candidate, false);
        ++limit.size;
        expect(candidate, true);
        limit.size = SIZE_MAX;
        expect(candidate, false);
        expect(dst, true);
    }

    ggml_backend_buffer_ptr arena(ggml_backend_buft_alloc_buffer(device, 8192));
    GGML_ASSERT(arena && ggml_backend_buffer_get_type(arena.get()) == device);
    auto layout = [](ggml_tensor & t, ggml_type type, int width) {
        t.type = type;
        t.ne[0] = width;
        t.nb[0] = ggml_type_size(type);
        t.nb[1] = ggml_row_size(type, width);
        t.nb[2] = t.nb[3] = t.nb[1]*t.ne[1];
    };
    for (int width : {160, 288, 64}) {
        ggml_tensor weight = root, candidate = dst;
        layout(weight, GGML_TYPE_Q3_0_ROCMFPX, width);
        layout(candidate, GGML_TYPE_F32, width);
        weight.buffer = candidate.buffer = arena.get();
        weight.data = address(arena.get(), 0);
        candidate.data = address(arena.get(), 4096);
        candidate.src[0] = &weight;
        GGML_ASSERT(ggml_nbytes(&weight) <= 4096 && ggml_nbytes(&candidate) <= 4096);
        expect(candidate, width == 160);
        if (width == 160) {
            layout(candidate, GGML_TYPE_F16, width);
            expect(candidate, false);
            layout(candidate, GGML_TYPE_F32, width);
            expect(candidate, true);
        }
        expect(dst, true);
    }

    // Relocate one input view at a time into the output arena. The other input stays separate.
    for (bool is_weight : {true, false}) {
        ggml_tensor parent = is_weight ? root : index_root;
        ggml_tensor view = is_weight ? w : ids;
        ggml_tensor candidate = dst;
        const size_t start = 512;
        GGML_ASSERT(view.view_offs <= start);
        parent.buffer = view.buffer = candidate.buffer = arena.get();
        parent.data = address(arena.get(), start - view.view_offs);
        view.data = address(arena.get(), start);
        view.view_src = &parent;
        candidate.src[is_weight ? 0 : 1] = &view;
        const size_t end = start + ggml_nbytes(&view);
        GGML_ASSERT(end % sizeof(float) == 0 && 4096 + ggml_nbytes(&candidate) <= ggml_backend_buffer_get_size(arena.get()));
        auto at = [&](size_t offset, bool supported) {
            candidate.data = address(arena.get(), offset);
            expect(candidate, supported);
        };
        at(4096, true);
        at(start, false);     // Same start.
        at(end, true);        // Adjacent half-open intervals.
        at(end - 4, false);   // Partial overlap by one F32 slot.
        at(4096, true);
        expect(dst, true);
    }
    check_no_dispatch();
}

void run_case(const test_case & c, ggml_backend_reg_t cpu_reg, const uint8_t * packed, size_t bytes,
              const int32_t * indices, size_t ni, uint8_t * output, size_t output_bytes) {
    const bool scheduled = c.mode == INDEX_CPU || c.mode == INDEX_PIN || c.mode == OUTPUT_PIN;
    const bool numerical = c.mode == DIRECT || c.mode == INDEX_CPU || c.mode == INDEX_PIN;
    GGML_ASSERT(scheduled == (cpu_reg != nullptr));
    GGML_ASSERT(packed && indices && ni == size_t(c.count + 2*c.index_prefix));
    GGML_ASSERT((output != nullptr) == numerical && output_bytes == (numerical ? 4u*c.k*c.count : 0));
    for (size_t i = 0; i < ni; ++i) {
        if (i >= size_t(c.index_prefix) && i < size_t(c.index_prefix + c.count)) {
            GGML_ASSERT(indices[i] >= 0 && indices[i] < c.rows);
        } else {
            GGML_ASSERT(indices[i] == -99);
        }
    }

    auto ctx = ggml_context_ptr(ggml_init({2*1024*1024, nullptr, true}));
    GGML_ASSERT(ctx);
    auto root = ggml_new_tensor_2d(ctx.get(), GGML_TYPE_Q3_0_ROCMFPX, c.k, c.rows + c.weight_prefix);
    root->nb[1] = c.pitch;
    root->nb[2] = root->nb[3] = c.pitch*root->ne[1];
    GGML_ASSERT(bytes == ggml_nbytes(root));
    auto w = c.weight_prefix ? ggml_view_2d(ctx.get(), root, c.k, c.rows, c.pitch, c.weight_prefix*c.pitch) : root;
    auto parent = ggml_new_tensor_1d(ctx.get(), GGML_TYPE_I32, ni);
    auto ids = c.index_prefix ? ggml_view_1d(ctx.get(), parent, c.count, c.index_prefix*sizeof(int32_t)) : parent;
    ggml_set_input(parent);
    auto dst = ggml_get_rows(ctx.get(), w, ids);
    GGML_ASSERT(ggml_hip_rocmfp4_fast_device(0));
    auto dev = ggml_backend_reg_dev_get(ggml_backend_cuda_reg(), 0);
    GGML_ASSERT(std::strcmp(ggml_backend_dev_name(dev), "ROCm0") == 0);
    auto device = ggml_backend_dev_buffer_type(dev);
    GGML_ASSERT(ggml_backend_dev_supports_op(dev, dst) && !ggml_hip_fp3_get_rows_supported(dst, 0, true));
    check_no_dispatch();
    if (c.mode == META || c.mode == BUFFERS) {
        if (c.mode == META) {
            check_metadata(dev, dst);
        } else {
            check_buffers(dev, dst, device);
        }
        std::fprintf(stderr, "FP3_REJECT %s kind=%s probe=ROCm0 hip_op=0 compute=0 ops=0 kernels=0\n",
                     c.id, c.mode == META ? "metadata" : "buffers");
        return;
    }

    auto hip = ggml_backend_ptr(ggml_backend_dev_init(dev, nullptr));
    GGML_ASSERT(hip && std::strcmp(ggml_backend_name(hip.get()), "ROCm0") == 0);
    const auto host = ggml_backend_cuda_host_buffer_type();
    const auto index_type = c.mode == INDEX_CPU ? ggml_backend_cpu_buffer_type() : c.mode == INDEX_PIN ? host : device;
    guarded_tensor weights(root, device), input(parent, index_type), result(dst, c.mode == OUTPUT_PIN ? host : device);
    ggml_backend_buffer_set_usage(root->buffer, GGML_BACKEND_BUFFER_USAGE_WEIGHTS);
    if (w != root) {
        GGML_ASSERT(ggml_backend_view_init(w) == GGML_STATUS_SUCCESS);
    }
    if (ids != parent) {
        GGML_ASSERT(ggml_backend_view_init(ids) == GGML_STATUS_SUCCESS);
    }
    GGML_ASSERT(ggml_backend_dev_supports_op(dev, dst) == (c.mode != OUTPUT_PIN));
    GGML_ASSERT(ggml_hip_fp3_get_rows_supported(dst, 0, true) == (c.mode == DIRECT));

    auto graph = ggml_new_graph_custom(ctx.get(), 16, false);
    ggml_build_forward_expand(graph, dst);
    GGML_ASSERT(ggml_graph_n_nodes(graph) == 1 + (w != root) + (ids != parent));
    for (int i = 0; i < ggml_graph_n_nodes(graph); ++i) {
        auto node = ggml_graph_node(graph, i);
        GGML_ASSERT(node == dst || ((node == w || node == ids) && node->op == GGML_OP_VIEW));
    }

    if (numerical) {
        ggml_backend_tensor_set(root, packed, 0, bytes);
        ggml_backend_tensor_set(parent, indices, 0, ni*sizeof(int32_t));
        ggml_backend_tensor_memset(dst, 0xff, 0, output_bytes);
    }

    if (scheduled) {
        GGML_ASSERT(ggml_backend_reg_dev_count(cpu_reg) == 1);
        auto cpu_dev = ggml_backend_reg_dev_get(cpu_reg, 0);
        GGML_ASSERT(ggml_backend_dev_type(cpu_dev) == GGML_BACKEND_DEVICE_TYPE_CPU);
        auto cpu = ggml_backend_ptr(ggml_backend_dev_init(cpu_dev, nullptr));
        GGML_ASSERT(cpu);
        ggml_backend_t backends[] = {hip.get(), cpu.get()};
        auto sched = ggml_backend_sched_ptr(ggml_backend_sched_new(backends, nullptr, 2, 64, false, false));
        GGML_ASSERT(sched);

        if (c.mode == OUTPUT_PIN) {
            GGML_ASSERT(!ggml_backend_supports_buft(hip.get(), host) && !ggml_backend_supports_op(hip.get(), dst));
            GGML_ASSERT(ggml_backend_supports_buft(cpu.get(), host) && ggml_backend_supports_op(cpu.get(), dst));
            GGML_ASSERT(ggml_backend_sched_alloc_graph(sched.get(), graph));
            auto assigned = ggml_backend_sched_get_tensor_backend(sched.get(), dst);
            GGML_ASSERT(assigned == cpu.get());
            check_no_dispatch();
            weights.check_guards(); input.check_guards(); result.check_guards();
            std::fprintf(stderr, "FP3_REJECT %s kind=scheduler backend=%s dst=%s hip_buft=0 hip_op=0 cpu_buft=1 cpu_op=1 alloc=1 compute=0 ops=0 kernels=0\n",
                         c.id, ggml_backend_name(assigned), ggml_backend_buffer_name(dst->buffer));
            return;
        }

        GGML_ASSERT(ggml_backend_sched_alloc_graph(sched.get(), graph));
        GGML_ASSERT(ggml_backend_sched_get_tensor_backend(sched.get(), dst) == hip.get());
        GGML_ASSERT(ggml_backend_sched_get_tensor_backend(sched.get(), ids) == cpu.get());
        auto actual = dst->src[1];
        GGML_ASSERT(dst->src[0] == w && actual != ids && actual->data != ids->data && !actual->view_src &&
                    ggml_backend_buffer_get_type(actual->buffer) == device);
        GGML_ASSERT(std::equal(actual->ne, actual->ne + 4, ids->ne) && std::equal(actual->nb, actual->nb + 4, ids->nb));
        GGML_ASSERT(ggml_hip_fp3_get_rows_supported(dst, 0, true));
        ggml_backend_tensor_memset(actual, 0xff, 0, c.count*sizeof(int32_t));
        struct observation {
            ggml_tensor * dst;
            const int32_t * indices;
            size_t bytes;
            int completed;
        } obs{dst, indices + c.index_prefix, c.count*sizeof(int32_t), 0};
        ggml_backend_sched_set_eval_callback(sched.get(), [](ggml_tensor * node, bool ask, void * user) {
            auto & seen = *static_cast<observation *>(user);
            if (node != seen.dst) {
                GGML_ASSERT(node->op == GGML_OP_VIEW);
                return false;
            }
            if (ask) {
                expect_bytes(node->src[1], seen.indices, seen.bytes);
            } else {
                ++seen.completed;
            }
            return true;
        }, &obs);
        GGML_ASSERT(ggml_backend_sched_graph_compute(sched.get(), graph) == GGML_STATUS_SUCCESS && obs.completed == 1);
        expect_bytes(actual, obs.indices, obs.bytes);
    } else {
        GGML_ASSERT(ggml_backend_graph_compute(hip.get(), graph) == GGML_STATUS_SUCCESS);
    }

    GGML_ASSERT(fp3_test_get_rows_calls == 1 && fp3_test_get_rows_launches == 1);
    expect_bytes(root, packed, bytes);
    expect_bytes(parent, indices, ni*sizeof(int32_t));
    weights.check_guards(); input.check_guards(); result.check_guards();
    ggml_backend_tensor_get(dst, output, 0, output_bytes);
    std::fprintf(stderr, "FP3_ROUTE %s backend=ROCm0 weight=ROCm0 index=%s->ROCm0 dst=ROCm0 split_copy=%d "
                 "weight_offset=%zu index_offset=%zu index_span=%zu compute=1 ops=%d kernels=%d\n",
                 c.id, ggml_backend_buft_name(index_type), scheduled, w->view_offs, ids->view_offs,
                 ggml_nbytes(ids), fp3_test_get_rows_calls, fp3_test_get_rows_launches);
}
} // namespace

extern "C" __declspec(dllexport) int evox2_hip3a_case(
        ggml_backend_reg_t cpu_reg, const char * id, const uint8_t * packed, size_t bytes,
        const int32_t * indices, size_t ni, uint8_t * output, size_t output_bytes) {
    if (id) {
        for (const auto & c : cases) {
            if (std::strcmp(c.id, id) == 0) {
                run_case(c, cpu_reg, packed, bytes, indices, ni, output, output_bytes);
                return 1;
            }
        }
    }
    return 0;
}
