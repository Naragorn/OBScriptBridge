#pragma once
#include "vm.hpp"
#include <array>
#include <string>
#include <string_view>

namespace bridge {
// The one lock of a private overlay. `kind` is the index of its key among the
// four private keys. Only the overlay's build decides it. MOO's script reads
// the model instead, so the two must agree on every activation.
struct Lock {
    static constexpr std::array<std::string_view, 4> names{"Gold", "Silver", "Iron", "Bronze"};
    // MOO's key forms and its quest arrays of keyhole bases, in the same order.
    static constexpr std::array<Word, 4> sources{0x0151517c, 0x0151517d, 0x0151517e, 0x0151517b};
    static constexpr std::array<Word, 4> roles{1720, 1719, 1718, 1717};

    Word kind{};
    Word keys = 3; // The overlays up to Phase 21 supply no bronze key.

    Word key(Word prefix) const { return prefix | (0xf40 + kind); }
    // MOO's script has a message of its own for the iron key.
    std::string refusal() const {
        return (kind == 2 ? "You need an " : "You need a ") + std::string(names.at(kind)) +
               " Key to open this lock.";
    }
    // Both locks of the private switch script name their key in a message.
    // Its length moves the statements behind it. See keyhole_script.dispatch.
    Word moved() const { return static_cast<Word>(refusal().size()) - 38; }
    Word scriptSize() const { return 1134 + (kind == 1 ? 0 : moved()); }
    void check() const {
        require(kind < names.size() && (keys == 4 || (keys == 3 && !kind)), "unknown lock kind");
    }
};
} // namespace bridge
