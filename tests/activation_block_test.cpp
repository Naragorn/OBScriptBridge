#include "activation_block.hpp"
#include <cassert>
#include <cstring>
#include <string_view>
#include <vector>

using namespace bridge;
using native::ActivationBlock;
namespace {
constexpr Word lock = 0x0d000f32;
template <std::size_t N> struct Block {
    alignas(8) std::array<unsigned char, N> data{};
    template <class T> void put(std::size_t offset, T value) {
        assert(offset + sizeof(value) <= data.size());
        std::memcpy(data.data() + offset, &value, sizeof(value));
    }
    void *ptr() { return data.data(); }
};
struct Extra : Block<0x28> {
    Extra(unsigned char type, void *next) {
        put(8, type);
        put(0x10, next);
    }
};
struct Reference : Block<0x138> {
    Reference(Word id, unsigned char type = 0x31) {
        put(8, type);
        put(0x10, id);
    }
};
double answer;
Word depth = 1;
int box, script, vars;
const void *sent;
bool success, touched;
unsigned originals;
bool original(const void *params, const char *code, void *ref, void *held, void *owner, void *vars_,
              double *result, Word *cursor) {
    assert(params == sent && !std::strcmp(code, "x") && *cursor == 5);
    assert(held == &box && owner == &script && vars_ == &vars);
    ++originals;
    touched = ref != nullptr;
    *cursor += 2;
    *result = answer;
    return success;
}
std::vector<void *> heard;
double seen;
double *shared;
void listener(void *ref) noexcept {
    seen = *shared; // The attached block is already off when the event runs.
    heard.push_back(ref);
}
template <class F> void reject(F attempt, std::string_view reason) {
    try {
        attempt();
    } catch (const Error &error) {
        assert(error.what() == reason);
        return;
    }
    throw Error("unsafe activation hook");
}
struct Table : Block<0x50> {
    Block<0x10> params;
    char name[11] = "OnActivate";
    Table() {
        put(0, static_cast<const char *>(name));
        put(0x10, Word(2));
        put(0x20, static_cast<unsigned char>(1));
        put(0x22, std::uint16_t(1));
        put(0x28, params.ptr());
        put(0x30, &original);
        params.put(8, Word(6));
        params.put(12, static_cast<unsigned char>(1));
    }
    ActivationBlock::Execute execute() {
        return native::field<ActivationBlock::Execute>(ptr(), 0x30);
    }
};
double call(Table &table, void *ref, bool expected = true) {
    double result = 7;
    shared = &result;
    Word cursor = 5;
    sent = table.params.ptr();
    assert(table.execute()(table.params.ptr(), "x", ref, &box, &script, &vars, &result, &cursor) ==
           expected);
    assert(cursor == 7);
    return result;
}
void table() {
    auto check = [](auto mutate) {
        Table bad;
        mutate(bad);
        reject(
            [&] {
                ActivationBlock::install(bad.ptr(), bad.params.ptr(), original, lock, listener,
                                         &depth);
            },
            "unexpected OnActivate block");
    };
    check([](Table &t) { t.name[2] = 'D'; });
    check([](Table &t) { t.put(0x10, Word(3)); });
    check([](Table &t) { t.put(0x20, static_cast<unsigned char>(0)); });
    check([](Table &t) { t.put(0x22, std::uint16_t(2)); });
    check([](Table &t) { t.params.put(8, Word(4)); });
    check([](Table &t) { t.params.put(12, static_cast<unsigned char>(0)); });
    check([](Table &t) { t.put(0x28, t.ptr()); });
    // Another plugin already replaced the handler.
    check([](Table &t) { t.put(0x30, &ActivationBlock::execute); });
    Table good;
    reject(
        [&] {
            ActivationBlock::install(good.ptr(), good.params.ptr(), original, 0, listener, &depth);
        },
        "invalid activation listener");
    reject(
        [&] {
            ActivationBlock::install(good.ptr(), good.params.ptr(), original, lock, nullptr,
                                     &depth);
        },
        "invalid activation listener");
    reject(
        [&] {
            ActivationBlock::install(good.ptr(), good.params.ptr(), original, lock, listener,
                                     nullptr);
        },
        "invalid activation listener");
    assert(good.execute() == original);
}
void dispatch() {
    static Table live;
    ActivationBlock::install(live.ptr(), live.params.ptr(), original, lock, listener, &depth);
    assert(live.execute() == ActivationBlock::execute);
    reject(
        [] {
            ActivationBlock::install(live.ptr(), live.params.ptr(), original, lock, listener,
                                     &depth);
        },
        "activation listener already installed");
    Reference button(lock), other(lock + 7), actor(lock, 0x32);
    success = true;
    answer = 0; // The engine evaluates this block every frame.
    assert(call(live, button.ptr()) == 0 && heard.empty());
    answer = 1;
    assert(call(live, other.ptr()) == 1 && call(live, actor.ptr()) == 1 && heard.empty());
    assert(call(live, nullptr) == 1 && !touched && heard.empty());
    success = false; // Bad arguments. The engine reports the script error.
    assert(call(live, button.ptr(), false) == 1 && heard.empty());
    success = true;
    assert(call(live, button.ptr()) == 0);
    assert(heard == std::vector<void *>{button.ptr()} && seen == 0);
    assert(call(live, button.ptr()) == 0 && heard.size() == 2 && originals == 7);
    // A flag left over outside an activation runs neither script.
    depth = 0;
    assert(call(live, button.ptr()) == 0 && heard.size() == 2);
    assert(call(live, other.ptr()) == 1);
    depth = 1;
}
void actor() {
    Reference button(lock), player(0x14, 0x32);
    reject([&] { native::actionRef(button.ptr()); }, "missing activation data");
    Extra action(0x13, nullptr), script(0x12, action.ptr());
    button.put(0x90, script.ptr());
    reject([&] { native::actionRef(button.ptr()); }, "missing activation data");
    button.put(0x9a, static_cast<unsigned char>(0xf7)); // Every type but 0x13.
    reject([&] { native::actionRef(button.ptr()); }, "missing activation data");
    button.put(0x9a, static_cast<unsigned char>(8));
    assert(native::actionRef(button.ptr()) == nullptr);
    action.put(0x20, player.ptr());
    assert(native::actionRef(button.ptr()) == player.ptr());
    Extra twice(0x13, script.ptr());
    button.put(0x90, twice.ptr());
    reject([&] { native::actionRef(button.ptr()); }, "duplicate activation data");
    script.put(0x10, script.ptr()); // A cycle must not hang the game.
    button.put(0x90, script.ptr());
    reject([&] { native::actionRef(button.ptr()); }, "invalid activation data");
}
} // namespace
int main() {
    table();
    dispatch();
    actor();
}
