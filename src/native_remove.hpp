#pragma once
#include "effect_command.hpp"
#include "gate_native.hpp"
#include "lock_kind.hpp"
#include <string_view>

namespace bridge::native {
// A synchronous, opt-in gameplay probe. Caller verifies the exact player
// overlay, authorizes one operation and checks the inventory afterwards.
class Removal {
  public:
    // OBSE64 GameScript.h ExecuteFunction. The two wrappers at 146A15BE0
    // and 146A0F8C0 pass these arguments to the parser at 146630750.
    using Execute = bool (*)(const void *, const char *, void *, void *, void *, void *, double *,
                             Word *);
    struct Command {
        const void *params;
        Execute execute;
    };

  private:
    Word prefix;
    Lookup lookup;
    const void *playerSlot;
    Command consume, notify;
    Lock lock;

    static Command resolve(std::uintptr_t base, bool item) {
        // CommandInfo and ParamInfo in GameScript.h, checked against the
        // Steam 1.512.105 command entries 148FBBE40 and 148FBC070.
        const auto *entry = reinterpret_cast<const void *>(base + (item ? 0x08fbbe40 : 0x08fbc070));
        auto params = pointer(entry, 0x28);
        auto fn = field<Execute>(entry, 0x30);
        require(
            field<Word>(entry, 0x10) == (item ? 0x1052u : 0x1059u) &&
                field<unsigned char>(entry, 0x20) == (item ? 1 : 0) &&
                field<std::uint16_t>(entry, 0x22) == (item ? 2 : 1) &&
                named(pointer(entry, 0), item ? "RemoveItem" : "Message") &&
                reinterpret_cast<std::uintptr_t>(fn) == base + (item ? 0x06a15be0 : 0x06a0f8c0) &&
                reinterpret_cast<std::uintptr_t>(params) == base + (item ? 0x08fb8c60 : 0x08fb89d0),
            "unexpected player command");
        require(
            field<Word>(params, 8) == (item ? 3u : 0u) && !field<unsigned char>(params, 12) &&
                (!item || (field<Word>(params, 0x18) == 1 && !field<unsigned char>(params, 0x1c))),
            "unexpected player command arguments");
        return {params, fn};
    }

    void *form(Word id, Word type) const {
        auto *result = lookup(id);
        checkForm(result, id, type);
        require(!(field<Word>(result, 0xc) & 0x20), "deleted player command form");
        return result;
    }

    // 14662F15B/191/1D3 and 14662F29C/2AF. Only fixed SCRO entries
    // are allowed. SCRV resolution would mutate the script's cached form.
    static void binding(void *script, Word index, void *expected) {
        void *node = static_cast<char *>(script) + 0x68;
        for (Word i = 1; i < index; ++i)
            node = pointer(node, 8);
        auto *entry = pointer(node, 0);
        require(!field<Word>(entry, 0x18) && pointer(entry, 0x10) == expected,
                "unexpected player script binding");
    }

    struct Context {
        void *player, *script, *locals;
        const char *code;
        void invoke(Command command, const char *data, Word start, Word end) const {
            double result{};
            Word cursor = start;
            require(command.execute(command.params, data, player, nullptr, script, locals, &result,
                                    &cursor) &&
                        cursor == end,
                    "native player command failed or consumed unexpected data");
        }
    };

    Context context(bool second) const {
        auto *player = form(0x14, 0x32);
        require(pointer(playerSlot, 0) == player, "wrong player singleton");
        auto *ref = form(prefix | (second ? 0xf39 : 0xf32), 0x31);
        constexpr Word mask = 0x400 | 0x20 | 0x800 | 0x1000 | 0x4000;
        require(field<unsigned char>(ref, 0x131) == prefix >> 24 &&
                    (field<Word>(ref, 0xc) & mask) == 0x400 &&
                    pointer(ref, 0x50) == form(0x228b7, 0x12) &&
                    pointer(ref, 0x80) == form(0x302f4, 0x30),
                "unexpected key switch");
        auto *script = form(prefix | 0xf51, 0x0d);
        // 14662F380 requires actual locals even for a literal integer.
        // 146630810 and 146630B54 require the initialized script flag.
        auto *locals = gate::Reader::scriptLocals(ref);
        require(pointer(locals, 0) == script && (field<Word>(script, 0xc) & 8) &&
                    field<Word>(script, 0x34) == 18 &&
                    field<Word>(script, 0x38) == lock.scriptSize() &&
                    field<Word>(script, 0x3c) == 6 && !field<unsigned char>(script, 0x40) &&
                    pointer(script, 0x50),
                "unexpected key switch script");
        binding(script, 11, player);
        binding(script, second ? 16 : 15, ref);
        return {player, script, locals, field<const char *>(script, 0x50)};
    }

  public:
    Removal(Word quest, Lookup find, const void *slot, Command removeItem, Command message,
            Lock kind = {})
        : prefix(quest & 0xff000000), lookup(find), playerSlot(slot), consume(removeItem),
          notify(message), lock(kind) {
        lock.check();
        require(prefix && prefix != 0xff000000 && quest == (prefix | 0xed3) && lookup && slot &&
                    consume.params && consume.execute && notify.params && notify.execute,
                "invalid native player bindings");
    }

    static Removal fromGame(std::uintptr_t base, Word quest, Lock kind = {}) {
        require(base, "missing player executable");
        // 146A15DE5 and 1465A8848/86A both read through the player
        // singleton slot identified in OBSE64 GameObjects.cpp.
        return {quest,
                lookupForBuild(base),
                reinterpret_cast<const void *>(base + 0x0941f708),
                resolve(base, true),
                resolve(base, false),
                kind};
    }

    void remove(Word owner, Word key, Word amount) const {
        // The three-key overlays also have a second, silver lock.
        const bool second = lock.keys == 3 && key == (prefix | 0xf41);
        require(owner == 0x14 && amount == 1 && (second || key == lock.key(prefix)),
                "unexpected player key removal");
        auto ctx = context(second);
        binding(ctx.script, second ? 14 : 13, form(key, 0x27));
        // Validate the existing private switch statement, including its
        // receiver and operand. Dispatch only RemoveItem, never the switch.
        Word start = second ? 570 : 248 + lock.moved();
        const std::uint8_t expected[]{0x1c, 0,   11, 0, 0x52, 0x10,
                                      10,   0,   2,  0, 'r',  std::uint8_t(second ? 14 : 13),
                                      0,    'n', 1,  0, 0,    0};
        require(!std::memcmp(ctx.code + start, expected, sizeof(expected)),
                "changed switch removal");
        ctx.invoke(consume, ctx.code, start + 8, start + 18);
    }

    void message(std::string_view text) const {
        require(!text.empty() && text.size() <= 255 && udf::plainText(text),
                "invalid player message");
        // 146A0F933 reads a counted string, then 146A0F942 and 146A0F9C0
        // read a 16-bit substitution count and a 32-bit display duration.
        std::array<char, 265> data{};
        data[0] = 1;
        data[2] = static_cast<char>(text.size());
        std::memcpy(data.data() + 4, text.data(), text.size());
        data[6 + text.size()] = 2;
        context(false).invoke(notify, data.data(), 0, static_cast<Word>(text.size()) + 10);
    }
};
} // namespace bridge::native
