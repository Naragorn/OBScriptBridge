#pragma once
#include "inventory_native.hpp"
#include "model_probe.hpp"

namespace bridge::probe::inventory {
struct Backend {
    Word quest;
    native::Lookup lookup;
    native::Condition count;
};

class Inventory final : public udf::InventorySource {
    Backend backend;
    mutable Word owner{}, item{};
    mutable int count{-1};

  public:
    explicit Inventory(Backend source) : backend(source) {}
    int itemCount(Word container, Word key) const override {
        require(count == -1, "duplicate inventory query");
        owner = container;
        item = key;
#ifdef _WIN32
        count = native::readKeyCount(backend.lookup, backend.count, backend.quest, container, key);
#else
        require(!backend.lookup && !backend.count, "native access from inventory host");
        auto prefix = backend.quest & 0xff000000;
        auto slot = container - (prefix | 0xf80);
        auto color = key - (prefix | 0xf40);
        require(slot < 5 && color < 4, "unknown inventory object");
        count = slot == color ? static_cast<int>(slot + 1) : 0;
#endif
        return count;
    }
    int observed(Word container, Word key) const {
        require(owner == container && item == key && count >= 0,
                "missing or misdirected inventory query");
        return count;
    }
};

inline bool openedPath(const udf::Environment &env, const udf::Script &open, udf::Form owner,
                       udf::Form hole, udf::Form key) {
    try {
        auto result = udf::call(env, open, {owner, hole, key});
        require(result.number() == 0, "unexpected return from key check");
        return false;
    } catch (const udf::PendingCommand &effect) {
        require(effect.script == open.body.id && effect.offset == 198 && effect.opcode == 0x1052 &&
                    effect.receiver == owner.id(),
                "unexpected keyhole command boundary");
        return true;
    }
}

inline bool trial(const udf::Script &selector, const udf::Script &open, Backend backend, Word slot,
                  Word color, std::ostream &out) {
    auto prefix = backend.quest & 0xff000000;
    auto links = selection::bindings<7>(backend.quest, color);
    auto container = 0xf80 + slot;
    links[5] = {0x01000000 | container, prefix | container};
    links[6] = {0x14, 0x14};
    Inventory inventory(backend);
    selection::Source source(backend.quest, backend.lookup);
    udf::Environment env(links, {}, &source, &inventory);
    auto hole = env.resolve(links[4].source);
    auto owner = env.resolve(links[5].source);
    auto key = udf::call(env, selector, {hole}).form();
    require(key == env.resolve(links[color].source), "wrong selected inventory key");
    auto hit = openedPath(env, open, owner, hole, key);
    auto count = inventory.observed(owner.id(), key.id());
    require(hit == (count > 0), "key branch disagrees with inventory");
    out << owner.id() << ' ' << hole.id() << ' ' << key.id() << ' ' << count
        << (hit ? " stop198\n" : " return0\n");
    return hit;
}

inline void exercise(Bytes model, Bytes inventory, Backend backend, std::ostream &out) {
    eachScript(model, 1, [&](const udf::Script &selector) {
        eachScript(inventory, 1, [&](const udf::Script &open) {
            require(selector.body.id == 0x01517a98 && open.body.id == 0x01521173,
                    "wrong keyhole pair");
            Word hits = 0;
            for (Word sweep = 1; sweep <= 2; ++sweep)
                for (Word slot = 0; slot < 5; ++slot)
                    for (Word color = 0; color < 4; ++color) {
                        out << sweep << ' ';
                        hits += trial(selector, open, backend, slot, color, out);
                    }
            require(hits == 8, "unexpected number of key matches");
            out << "PASS 40 " << (40 - hits) << ' ' << hits << '\n';
        });
    });
}
} // namespace bridge::probe::inventory
