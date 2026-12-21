#pragma once
#include "native_fields.hpp"
#include "quest_native.hpp"

namespace bridge::native {
// One synchronous scan in the fully loaded player test interior. Never keep
// the list cursor across a game tick, a mutation or a cell transition.
class Search {
    Lookup lookup;
    void *cell;
    void *cursor{};
    Word visited{};
    bool scanning{};

    void *form(Word id, Word type) const {
        require(id, "null cell search identity");
        auto *object = lookup(id);
        checkForm(object, id, type);
        require(!(field<Word>(object, 0xc) & 0x20), "deleted cell search form");
        return object;
    }

    // OBSE64 GameObjects.h and the same placed REFR fields validated by
    // gate::Placement. Check live registration independently of the list.
    Word activator(void *ref) const {
        auto id = field<Word>(ref, 0x10);
        require(form(id, 0x31) == ref && pointer(ref, 0x80) == cell,
                "unexpected activator in player cell");
        auto *object = pointer(ref, 0x50);
        auto baseId = field<Word>(object, 0x10);
        require(form(baseId, 0x12) == object, "wrong activator base");
        return baseId;
    }

    void checkCell() const {
        require(form(0x302f4, 0x30) == cell && pointer(form(0x14, 0x32), 0x80) == cell,
                "unexpected player search cell");
    }

  public:
    Search(Lookup find, Word quest) : lookup(find), cell(nullptr) {
        auto prefix = quest & 0xff000000;
        require(find && prefix && prefix != 0xff000000 && quest == (prefix | 0xed3),
                "invalid search context");
        form(quest, 0x3b);
        cell = form(0x302f4, 0x30);
        checkCell();
    }
    static Search fromGame(std::uintptr_t base, Word quest) {
        return Search(lookupForBuild(base), quest);
    }

    Word base(Word ref) const {
        checkCell();
        return activator(form(ref, 0x31));
    }

    Word first(Word type) {
        require(type == 18, "expected GetFirstRef ACTI");
        // OBSE64 GameForms.h TESObjectCELL::objectList. Steam 1.512.105
        // initializes the embedded data and next fields at 146654836/83D.
        cursor = static_cast<char *>(cell) + 0xb8;
        visited = 0;
        scanning = true;
        return next();
    }

    Word next() {
        require(scanning, "GetNextRef without active scan");
        checkCell();
        // 146656474..4A2 and 146660097..0BD traverse head first, then +8.
        // Match xOBSE Commands_MiscReference.cpp's default type filter.
        // This stable post-load probe does not query the model loader queue.
        while (cursor) {
            require(++visited <= 4096, "unbounded cell object list");
            auto *ref = pointer(cursor, 0);
            cursor = pointer(cursor, 8);
            // Taken (0x22) includes the deleted bit. Skip both by default.
            if (!ref || (field<Word>(ref, 0xc) & 0x20) || field<unsigned char>(ref, 8) != 0x31)
                continue;
            if (field<unsigned char>(pointer(ref, 0x50), 8) != 0x12)
                continue;
            activator(ref);
            return field<Word>(ref, 0x10);
        }
        scanning = false;
        return 0;
    }
};
} // namespace bridge::native
