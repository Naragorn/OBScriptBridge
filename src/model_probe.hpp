#pragma once
#include "model_native.hpp"
#include "ref_fixture.hpp"
#include <string>

namespace bridge::probe {
namespace selection {
// One snapshot on the game thread. The VM only sees form identities and
// model strings. No engine pointer survives the comparison.
class Source final : public udf::ObjectSource {
    Word owner;
    native::Lookup lookup;
    mutable std::string observed;
    mutable Word queries{};

  public:
    Source(Word quest, native::Lookup fn) : owner(quest), lookup(fn) {}
    udf::Model model(Word loaded) const override {
        auto first = (owner & 0xff000000) | 0xf60;
        require(loaded >= first && loaded < first + 8, "unexpected model receiver");
        auto base = loaded + 0x10;
#ifdef _WIN32
        auto result = native::readModel(lookup, owner, loaded, base);
#else
        require(!lookup, "native access from host");
        constexpr std::string_view paths[]{R"(MOO\Architecture\Event\KeyholeGold.nif)",
                                           R"(MOO\Architecture\Event\KeyholeSilver.nif)",
                                           R"(MOO\Architecture\Event\KeyholeIron.nif)",
                                           R"(MOO\Architecture\Event\KeyholeBronze.nif)",
                                           R"(Test\kEyHoLeGoLd.NiF)",
                                           R"(Test\KeyholeSilver.nif.bak)",
                                           R"(Test\KeyholeGoldX.nif)",
                                           R"(Test\KeyholeIron.nif\KeyholeSilver.nif)"};
        udf::Model result{base, paths[loaded - first]};
#endif
        if (!queries)
            observed = result.path;
        require(observed == result.path && result.base == base, "changed model binding");
        ++queries;
        return {result.base, observed};
    }
    Word trace(std::ostream &out) const {
        require(queries && queries <= 3 && !observed.empty(), "missing model comparison");
        out << queries << ' ';
        constexpr char hex[] = "0123456789abcdef";
        for (unsigned char c : observed)
            out << hex[c >> 4] << hex[c & 15];
        out << '\n';
        return queries;
    }
};

template <std::size_t N = 5> inline std::array<udf::Mapping, N> bindings(Word quest, Word index) {
    static_assert(N >= 5);
    constexpr Word sourceKeys[]{0x0151517c, 0x0151517d, 0x0151517e, 0x0151517b};
    auto prefix = quest & 0xff000000;
    auto id = 0xf60 + index;
    auto first = prefix | 0xf40;
    std::array<udf::Mapping, N> links{};
    for (Word i = 0; i < 4; ++i)
        links[i] = {sourceKeys[i], first + i};
    links[4] = {0x01000000 | id, prefix | id};
    return links;
}

inline Word select(const udf::Script &script, Word quest, native::Lookup lookup, Word index,
                   std::ostream &out) {
    auto links = bindings(quest, index);
    auto first = links[0].loaded;
    Source source(quest, lookup);
    udf::Environment env(links, {}, &source);
    auto receiver = env.resolve(links[4].source);
    auto key = udf::call(env, script, {receiver}).form();
    env.check(key);
    require(key.id() >= first && key.id() < first + 4, "unrecognized key");
#ifdef _WIN32
    native::checkKey(lookup, key.id());
#endif
    out << receiver.id() << ' ' << (receiver.id() + 0x10) << ' ' << key.id() << ' ';
    return source.trace(out);
}

inline void exercise(Bytes bytes, Word quest, native::Lookup lookup, std::ostream &out) {
    eachScript(bytes, 1, [&](const udf::Script &script) {
        require(script.body.id == 0x01517a98, "wrong model probe");
        Word total = 0;
        for (Word i = 0; i < 8; ++i)
            total += select(script, quest, lookup, i, out);
        require(total == 17, "unexpected number of model queries");
        out << "PASS 8 " << total << '\n';
    });
}
} // namespace selection
} // namespace bridge::probe
