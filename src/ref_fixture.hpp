#pragma once
#include "udf.hpp"
#include <ostream>
#include <vector>

namespace bridge::probe {
// Views are valid only for the duration of visit. No ESP bytes are distributed.
template <class Visit> void eachScript(Bytes bytes, Word expected, Visit visit) {
    Reader in{bytes};
    require(in.u32() == expected, "wrong function bundle size");
    std::vector<udf::Local> locals;
    std::vector<udf::Link> links;
    Word previous = 0;
    for (Word i = 0; i < expected; ++i) {
        Function function{in.u32(), 0, in.u32(), {}};
        require(function.id > previous, "duplicate or unordered script");
        previous = function.id;
        locals.clear();
        links.clear();
        for (auto n = in.u32(); n; --n)
            locals.push_back({in.u32(), in.u32()});
        for (auto n = in.u32(); n; --n) {
            auto kind = in.u32();
            require(kind <= 1, "bad reference kind");
            links.push_back({kind == 1, in.u32()});
        }
        function.code = in.take(in.u32());
        visit(udf::Script{function, locals, links});
    }
    in.end();
}

// Select one script by ID. Nest calls to keep several views alive.
template <class Visit> void withScript(Bytes bytes, Word expected, Word id, Visit visit) {
    bool found = false;
    eachScript(bytes, expected, [&](const udf::Script &script) {
        if (script.body.id != id)
            return;
        found = true;
        visit(script);
    });
    require(found, "missing script in bundle");
}

// These are identity tests, not dereferences. The quest is the live fixture
// anchor. Other entries are controlled identities, including remapped forms
// from MOO which are deliberately not installed in the game.
inline constexpr Word factionItems[]{0x013e80eb, 0x013e80ec, 0x013e80f1, 0x013e80f2, 0x013e80f3,
                                     0x013e80f4, 0x013eb7e5, 0x013eb7e6, 0x013e80e9, 0x013e80ea,
                                     0x013e80e3, 0x013e80e4, 0x013e80ed, 0x013e80ee};
inline constexpr Word locked[]{0x24daa, 0x24da9, 0x2cf7c};
inline constexpr Word rocks[]{0x9c72c, 0x3cfcb, 0x3d011, 0x250a2, 0x9c4ea, 0x9c4e1};

inline Word testReferences(const udf::Script &script, Word source, Word loaded) {
    using namespace udf;
    std::vector<Mapping> forms{{source, loaded}};
    for (auto id : factionItems)
        forms.push_back({id, (id & 0x00ffffff) | 0xfd000000});
    for (auto id : locked)
        forms.push_back({id, id});
    for (auto id : rocks)
        forms.push_back({id, id});
    Environment env(forms);
    auto quest = env.resolve(source);
    require(quest.id() == loaded, "wrong quest identity");
    auto id = script.body.id;
    if (id == 0x015fbb93 || id == 0x015ef50e || id == 0x015ef510) {
        auto other = env.resolve(factionItems[0]);
        for (auto expected : {quest, other, Form{}}) {
            auto first = expected == quest ? other : quest;
            auto actual = id == 0x015fbb93 ? call(env, script, {expected})
                                           : call(env, script, {first, expected});
            require(actual.form() == expected, "wrong forwarded reference");
        }
        return 3;
    }
    std::span<const Word> cases;
    if (id == 0x014404ff)
        cases = factionItems;
    else if (id == 0x014f973c)
        cases = locked;
    else {
        require(id == 0x01508120, "unexpected reference probe");
        cases = rocks;
    }
    Word count = 0;
    for (auto target : cases) {
        Word expected = id == 0x014404ff ? 1 + count / 2 : 1;
        require(call(env, script, {env.resolve(target)}).number() == expected,
                "reference comparison failed");
        ++count;
    }
    for (auto miss : {quest, Form{}}) {
        require(call(env, script, {miss}).number() == 0, "unexpected reference match");
        ++count;
    }
    return count;
}

inline void exercise(Bytes bytes, Word source, Word loaded, std::ostream &out) {
    Word total = 0;
    eachScript(bytes, 6, [&](const udf::Script &script) {
        auto count = testReferences(script, source, loaded);
        out << script.body.id << ' ' << count << '\n';
        total += count;
    });
    require(total == 38, "incomplete reference trial");
    out << "PASS " << total << '\n';
}
} // namespace bridge::probe
