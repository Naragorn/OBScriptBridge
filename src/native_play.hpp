#pragma once
#include "gate_place.hpp"
#include "model_native.hpp"
#include "native_remove.hpp"

namespace bridge::native {
// Synchronous on the game thread, only in the pinned player overlay. Resolve
// both ends of the live link at preflight and again for each command.
class PlayGroup {
    Word prefix, buttonId;
    Lookup lookup;
    Removal::Command command;
    Lock lock;

    static Removal::Command resolve(std::uintptr_t base) {
        // Steam 1.512.105. OBSE64 GameScript.cpp/.h place command 1013 at
        // 148FBA4A0 + 0x13 * sizeof(CommandInfo). Its wrapper at 146A13F30
        // passes thisObj (R8), script, locals and cursor to 146630750.
        const auto *entry = reinterpret_cast<const void *>(base + 0x08fbaa90);
        const auto *params = pointer(entry, 0x28);
        auto fn = field<Removal::Execute>(entry, 0x30);
        require(field<Word>(entry, 0x10) == 0x1013 && field<unsigned char>(entry, 0x20) == 1 &&
                    field<std::uint16_t>(entry, 0x22) == 2 &&
                    named(pointer(entry, 0), "PlayGroup") &&
                    reinterpret_cast<std::uintptr_t>(fn) == base + 0x06a13f30 &&
                    reinterpret_cast<std::uintptr_t>(params) == base + 0x08fb8d60,
                "unexpected PlayGroup command");
        require(field<Word>(params, 8) == 0xa && !field<unsigned char>(params, 12) &&
                    field<Word>(params, 0x18) == 1 && !field<unsigned char>(params, 0x1c),
                "unexpected PlayGroup parameters");
        return {params, fn};
    }

    void *form(Word id, Word type) const {
        auto *object = lookup(id);
        checkForm(object, id, type);
        require(!(field<Word>(object, 0xc) & 0x20), "deleted animation form");
        return object;
    }

    void *placed(Word id, Word model, void *cell, float scale,
                 const gate::detail::Transform &target) const {
        auto *ref = form(id, 0x31);
        constexpr Word mask = 0x400 | 0x20 | 0x800 | 0x1000 | 0x4000;
        require(field<unsigned char>(ref, 0x131) == prefix >> 24 &&
                    (field<Word>(ref, 0xc) & mask) == 0x400 && field<unsigned char>(ref, 0x40) &&
                    pointer(ref, 0x50) == form(model, 0x12) && pointer(ref, 0x80) == cell &&
                    field<float>(ref, 0x70) == scale &&
                    gate::detail::matchesLive(field<gate::detail::Transform>(ref, 0x60), target),
                "unexpected animation reference");
        return ref;
    }

    static void link(void *button, void *door) {
        // GetParentRef 146A0D5D3 -> 14657E640 -> 146617350. Type 3F is
        // ExtraEnableStateParent (OBSE64 GameBSExtraData.h). 146617360
        // reads the pointer at +18, 146620771 writes it on the setter path.
        require(field<unsigned char>(button, 0x9f) & 0x80, "missing switch parent flag");
        bool found = false;
        Word n = 0;
        for (auto *node = pointer(button, 0x90); node; node = pointer(node, 0x10)) {
            require(++n <= 128, "invalid switch extra list");
            if (field<unsigned char>(node, 8) == 0x3f) {
                require(!found && pointer(node, 0x18) == door, "wrong or duplicate switch parent");
                found = true;
            }
        }
        require(found, "missing switch parent");
    }

    struct Context {
        void *target, *script, *locals;
        const char *code;
        Word start;
    };
    Context context(Word receiver) const {
        const Word doorId = prefix | 0xf31;
        require(receiver == buttonId || receiver == doorId, "unexpected PlayGroup receiver");
        const bool silver = buttonId == (prefix | 0xf39);
        const float y = silver ? 3584.f : 4096.f;
        constexpr float pi = std::numbers::pi_v<float>;
        auto *cell = form(0x302f4, 0x30);
        auto *button = placed(buttonId, 0x228b7, cell, 1, {pi / 2, 512, y + 88, 2152});
        auto *door = placed(doorId, 0x1e7a5, cell, .86f, {pi, 0, y, 2122});
        link(button, door);

        // Both literal commands run in the calling switch's context. Change
        // only thisObj for the explicit gate receiver. Never run Activate.
        auto *script = form(prefix | 0xf51, 0xd);
        auto *locals = gate::Reader::scriptLocals(button);
        require(pointer(locals, 0) == script && (field<Word>(script, 0xc) & 8) &&
                    field<Word>(script, 0x34) == 18 &&
                    field<Word>(script, 0x38) == lock.scriptSize() &&
                    field<Word>(script, 0x3c) == 6 && !field<unsigned char>(script, 0x40),
                "unexpected switch script for animation");
        auto *code = field<const char *>(script, 0x50);
        Word at = silver ? 599 : 277 + lock.moved();
        constexpr unsigned char expected[]{0x13, 0x10, 9, 0, 2, 0, 3, 0, 'n', 1, 0, 0, 0};
        require(code && !std::memcmp(code + at, expected, sizeof(expected)),
                "changed switch animation");
        return {receiver == buttonId ? button : door, script, locals, code, at + 4};
    }

  public:
    PlayGroup(Word quest, Lookup find, Removal::Command play, Word material, Lock kind = {})
        : prefix(quest & 0xff000000), buttonId(prefix | (material == 44 ? 0xf32 : 0xf39)),
          lookup(find), command(play), lock(kind) {
        lock.check();
        require((lock.keys == 3 || material == 44) && prefix && prefix != 0xff000000 &&
                    quest == (prefix | 0xed3) && lookup && command.params && command.execute &&
                    (material == 43 || material == 44),
                "invalid animation bindings");
    }
    static PlayGroup fromGame(std::uintptr_t base, Word quest, Word material = 44, Lock kind = {}) {
        require(base, "missing animation executable");
        return {quest, lookupForBuild(base), resolve(base), material, kind};
    }

    void check(Word receiver) const { context(receiver); }
    Word parent(Word receiver) const {
        require(receiver == buttonId, "expected private key switch");
        check(receiver);
        return prefix | 0xf31;
    }
    // Validate the live switch and its link before reading the base's string.
    udf::Model model(Word receiver) const {
        require(receiver == buttonId, "expected private key switch");
        check(receiver);
        return activatorModel(form(0x228b7, 0x12));
    }
    void play(Word receiver, Word group, Word flags) const {
        require(group == 3 && flags == 1, "expected PlayGroup Forward 1");
        auto ctx = context(receiver);
        Word cursor = ctx.start;
        double result{};
        // Handler success also covers missing animations (146A143BB).
        // The player trial checks actual passage through the gate.
        require(command.execute(command.params, ctx.code, ctx.target, nullptr, ctx.script,
                                ctx.locals, &result, &cursor) &&
                    cursor == ctx.start + 9,
                "PlayGroup failed or consumed unexpected operands");
    }
};
} // namespace bridge::native
