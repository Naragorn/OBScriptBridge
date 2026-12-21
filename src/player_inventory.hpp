#pragma once
#include "ref_fixture.hpp"
#include <sstream>

namespace bridge::probe::player {
// The separate gameplay overlay supplies both Phase 9 locks and the iron key
// identity used by the original player's missing-key message branch.
template <class Gates> struct Inventory final : udf::InventorySource {
    const Gates &gates;
    Word expected;
    mutable int count{-1};
    Inventory(const Gates &reader, Word key) : gates(reader), expected(key) {}
    int itemCount(Word container, Word item) const override {
        require(container == 0x14 && item == expected && count == -1,
                "unexpected player inventory query");
        count = gates.count(item);
        return count;
    }
};

template <class Gates>
void check(const udf::Script &script, Word prefix, Word index, const Gates &gates,
           std::ostream &out) {
    constexpr Word forms[]{0x0151517c, 0x0151517d};
    auto id = prefix | (0xf40 + index);
    const udf::Mapping links[]{{0x14, 0x14},
                               {1, prefix | (index ? 0xf39 : 0xf32)},
                               {forms[index], id},
                               {0x0151517e, prefix | 0xf42}};
    Inventory inventory(gates, id);
    udf::Environment env(links, {}, nullptr, &inventory);
    try {
        udf::call(env, script, {env.resolve(0x14), env.resolve(1), env.resolve(forms[index])});
    } catch (const udf::PendingCommand &effect) {
        bool hit = inventory.count > 0;
        require(inventory.count >= 0 && effect.script == script.body.id &&
                    effect.offset == (hit ? 198u : 141u) &&
                    effect.opcode == (hit ? 0x1052u : 0x160eu) &&
                    effect.receiver == (hit ? 0x14u : 0u),
                "unexpected player keyhole branch");
        out << ' ' << id << ' ' << inventory.count << ' ' << effect.offset;
        return;
    }
    throw Error("missing player keyhole command boundary");
}

template <class Gates> std::string snapshot(Bytes raw, Word quest, const Gates &gates) {
    auto prefix = quest & 0xff000000;
    require(prefix && prefix != 0xff000000 && quest == (prefix | 0xed3), "unexpected player quest");
    std::ostringstream result;
    result << quest << " 20";
    eachScript(raw, 1, [&](const udf::Script &script) {
        require(script.body.id == 0x01521173, "unexpected player script");
        for (Word i = 0; i < 2; ++i)
            check(script, prefix, i, gates, result);
    });
    return result.str();
}
} // namespace bridge::probe::player
