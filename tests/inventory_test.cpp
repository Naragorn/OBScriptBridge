#include "object_command.hpp"
#include "player_inventory.hpp"
#include "ref_fixture.hpp"
#include <cassert>
#include <fstream>
#include <iterator>
#include <vector>

using namespace bridge;
using namespace bridge::udf;

namespace {
using Code = std::vector<std::uint8_t>;
constexpr Word owner = 0xfe004567, item = 0x81004567;
constexpr Mapping links[]{{1, owner}, {2, item}, {3, 0xfd000001}};
constexpr Local locals[]{{3, 0}, {4, 0}, {5, 0}};
constexpr Link refs[]{{true, 3}, {true, 4}, {false, 2}, {false, 1}, {false, 3}};
struct Items : InventorySource {
    mutable unsigned calls{};
    int count = 3;
    int itemCount(Word container, Word key) const override {
        require(container == owner && key == item, "unexpected form");
        ++calls;
        return count;
    }
};
template <class F> void reject(F attempt) {
    try {
        attempt();
    } catch (const Error &) {
        return;
    }
    throw Error("unsafe inventory command");
}
void append(Code &a, const Code &b) {
    a.insert(a.end(), b.begin(), b.end());
}
Code function(Code body) {
    append(body, {0x11, 0, 0, 0});
    Code code{0x1d, 0, 0, 0, 0x10, 0, 15, 0, 7, 0, std::uint8_t(body.size()), 0, 0,
              0,    1, 2, 3, 0,    4, 4,  0, 4, 0};
    append(code, body);
    return code;
}
Code expression(bool extended, std::uint8_t receiver, Code args) {
    Code cmd;
    if (extended)
        cmd = {'X', receiver, 0};
    else {
        cmd = {' '};
        if (receiver)
            append(cmd, {'r', receiver, 0});
        cmd.push_back('X');
    }
    append(cmd, {0x2f, 0x10, std::uint8_t(args.size() + (extended ? 2 : 0)), 0});
    append(cmd, args);
    if (extended) {
        Code result{0x84, 0x18, std::uint8_t(cmd.size() + 3), 0, 1, std::uint8_t(cmd.size() + 2),
                    0};
        append(result, cmd);
        return function(result);
    }
    Code set{0x15, 0, std::uint8_t(cmd.size() + 5), 0, 'f', 5, 0, std::uint8_t(cmd.size()), 0};
    append(set, cmd);
    append(set, {0x84, 0x18, 9, 0, 1, 8, 0, 'V', 0, 0, 0, 5, 0});
    return function(set);
}
double run(const Environment &env, const Code &code, Form who, Form what) {
    Script f{{0x1234, 0, 5, code}, locals, refs};
    return call(env, f, {who, what}).number();
}
void counts() {
    Items inventory;
    Environment env(links, {}, nullptr, &inventory);
    auto who = env.resolve(1), what = env.resolve(2);
    for (bool ext : {false, true}) {
        auto body = expression(ext, 1, {1, 0, 'r', 2, 0});
        for (int count : {0, 1, 3, 32768, 100000}) {
            inventory.count = count;
            assert(run(env, body, who, what) == count);
            assert(run(env, expression(ext, 4, {1, 0, 'r', 3, 0}), who, what) == count);
        }
        inventory.count = -1;
        reject([&] { run(env, body, who, what); });
        auto previous = inventory.calls;
        if (ext)
            reject([&] { run(env, body, {}, what); });
        else
            assert(run(env, body, {}, what) == 0);
        reject([&] { run(env, body, who, {}); });
        reject([&] { run(env, body, what, who); });
        reject([&] { run(env, expression(ext, 0, {1, 0, 'r', 2, 0}), who, what); });
        for (auto args : {Code{}, Code{0, 0}, Code{1, 0, 'r', 0, 0}, Code{1, 0, 'r', 2},
                          Code{1, 0, 'r', 2, 0, 0}, Code{2, 0, 'r', 2, 0}, Code{1, 0, 'f', 4, 0},
                          Code{1, 0, 'r', 6, 0}})
            reject([&] { run(env, expression(ext, 1, args), who, what); });
        reject([&] { run(env, expression(ext, 1, {1, 0, 'r', 0, 0}), {}, what); });
        reject([&] { run(env, expression(ext, 1, {1, 0, 'r', 6, 0}), {}, what); });
        assert(inventory.calls == previous);
        Environment other(links);
        reject([&] { run(other, body, other.resolve(1), other.resolve(2)); });
        reject([&] { env.itemCount(who, other.resolve(2)); });
        reject([&] { env.itemCount(other.resolve(1), what); });
    }
}
void boundaries() {
    Environment env(links);
    auto who = env.resolve(1), what = env.resolve(2);
    Code block{0x16, 0, 6, 0, 1,   0, 2, 0,   ' ', '0', 0x1c, 0, 1,    0, 0x52, 0x10,
               10,   0, 2, 0, 'r', 2, 0, 'n', 1,   0,   0,    0, 0x19, 0, 0,    0};
    assert(run(env, function(block), who, what) == 0);
    block[9] = '1';
    try {
        run(env, function(block), who, what);
        assert(false);
    } catch (const PendingCommand &stop) {
        assert(stop.script == 0x1234 && stop.offset == 33 && stop.opcode == 0x1052 &&
               stop.receiver == owner);
    }
    block[9] = '0';
    for (auto invalid : {0, 6}) {
        block[12] = invalid;
        reject([&] { run(env, function(block), who, what); });
    }
    block[12] = 1;
    block[14] = 0x19;
    block[15] = 0;
    reject([&] { run(env, function(block), who, what); });
    block[14] = 0x52;
    block[15] = 0x10;
    block[16] = 100;
    reject([&] { run(env, function(block), who, what); });
}
void liveChecks(Bytes raw) {
    struct Gate {
        int gold{}, silver{};
        mutable int calls{};
        int count(Word key) const {
            ++calls;
            assert(key == 0x0d000f40 || key == 0x0d000f41);
            return key == 0x0d000f40 ? gold : silver;
        }
    } gate;
    auto read = [&] { return probe::player::snapshot(raw, 0x0d000ed3, gate); };
    assert(read() == "218107603 20 218107712 0 141 218107713 0 141");
    gate.silver = 1;
    assert(read() == "218107603 20 218107712 0 141 218107713 1 198");
    gate.gold = 1;
    assert(read() == "218107603 20 218107712 1 198 218107713 1 198");
    assert(gate.calls == 6);
    gate.gold = -1;
    reject(read);
    reject([&] { probe::player::snapshot(raw, 0x0d100ed3, gate); });
    reject([&] { probe::player::snapshot(raw.first(497), 0x0d000ed3, gate); });
    assert(gate.calls == 7);
}
void playerPaths(const char *file) {
    std::ifstream in(file, std::ios::binary);
    Code raw{std::istreambuf_iterator<char>(in), {}};
    liveChecks(raw);
    probe::eachScript(raw, 1, [](const Script &open) {
        struct Player : InventorySource {
            int amount{};
            Word expected{};
            mutable Word calls{};
            int itemCount(Word container, Word key) const override {
                assert(container == 0x14 && key == expected);
                ++calls;
                return amount;
            }
        } contents;
        constexpr Mapping forms[]{{0x14, 0x14},
                                  {1, 0x80000010},
                                  {0x0151517c, 0x81000011},
                                  {0x0151517d, 0x82000011},
                                  {0x0151517e, 0x83000011},
                                  {0x0151517b, 0x84000011}};
        Environment env(forms, {}, nullptr, &contents);
        for (auto amount : {0, 1, 32768, 2147483647}) {
            contents.amount = amount;
            for (Word i = 2; i < 6; ++i) {
                contents.expected = forms[i].loaded;
                try {
                    call(env, open,
                         {env.resolve(0x14), env.resolve(1), env.resolve(forms[i].source)});
                    assert(false);
                } catch (const PendingCommand &stop) {
                    assert(stop.script == 0x01521173);
                    assert(stop.offset == (amount ? 198u : i == 4 ? 91u : 141u));
                    assert(stop.opcode == (amount ? 0x1052u : 0x160eu));
                    assert(stop.receiver == (amount ? 0x14u : 0u));
                }
            }
        }
        assert(contents.calls == 16);
    });
}
} // namespace
int main(int argc, char **argv) {
    assert(argc == 2);
    playerPaths(argv[1]);
    counts();
    boundaries();
}
