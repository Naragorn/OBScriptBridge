#pragma once
#include "vm.hpp"
#include <map>
#include <openssl/sha.h>
#include <utility>

// Host only. Index by immutable body content so overlapping fragments can
// be mapped back to their SCDA offsets without retaining any game pointers.
namespace bridge::audit {
using Digest = std::array<unsigned char, SHA256_DIGEST_LENGTH>;
struct Stats {
    std::size_t entries{};
    std::map<std::size_t, std::size_t> offsets;
};
inline std::map<std::pair<Word, Digest>, Stats> traces;

class FrameTrace {
    std::size_t size;
    Stats &stats;
    static Stats &lookup(const Function &script) {
        Digest digest{};
        require(SHA256(script.code.data(), script.code.size(), digest.data()) != nullptr,
                "body digest failed");
        return traces[{script.id, digest}];
    }

  public:
    explicit FrameTrace(const Function &script) : size(script.code.size()), stats(lookup(script)) {
        ++stats.entries;
    }
    void visit(Reader body) {
        require(body.tail.size() <= size, "bad dispatch offset");
        ++stats.offsets[size - body.tail.size()];
    }
};
} // namespace bridge::audit
