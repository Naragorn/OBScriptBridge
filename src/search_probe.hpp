#pragma once
#include "search_vm.hpp"
#include <sstream>

namespace bridge::probe {
struct GateFinder {
    virtual Word find(Word ref) = 0;

  protected:
    ~GateFinder() = default;
};

// One-based parallel Form arrays for the single gold keyhole in seed 1871.
// These are the private overlay's stock bases, never placed reference IDs.
template <class Cell> class SearchTrial final : public GateFinder {
    Bytes raw;
    Cell &cell;
    std::ostringstream log;
    bool started{};
    static constexpr std::array<Word, 2> gates{0, 0x1e7a5}, gold{0, 0x228b7}, absent{};

  public:
    SearchTrial(Bytes bytes, Cell &source) : raw(bytes), cell(source) {}
    Word size(Word slot) const {
        require(slot == 1706, "unexpected gate size slot");
        return gates.size();
    }
    Word at(Word slot, Word i) const {
        require(slot == 1706 || slot == 1707 || (slot >= 1717 && slot <= 1720),
                "unknown gate array");
        return (slot == 1706 ? gates : slot == 1720 ? gold : absent).at(i);
    }
    Word base(Word ref) {
        auto result = cell.base(ref);
        if (started)
            log << ' ';
        log << ref << ' ' << result;
        return result;
    }
    Word first(Word type) {
        started = true;
        return cell.first(type);
    }
    Word next() { return cell.next(); }
    Word find(Word ref) override {
        require(!started, "repeated gate search");
        return search::run(raw, ref, *this);
    }
    std::string trace() const { return log.str(); }
};
} // namespace bridge::probe
