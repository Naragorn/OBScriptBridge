#pragma once
#include "gate_native.hpp"

namespace bridge::native {
// MOO's `open` latch of the key switch. It lives in `opened` (local 1) of the
// script attached to the switch, so every save carries its own value. The
// engine marks the locals as changed after the script run of an activation
// (0x1465792D8, flag 0x4000000) unless a command asked it to rebuild the cell
// list, which this script cannot. It writes them at 0x14661EC0E and replaces the
// whole list on a load (0x14661DC78). Resolve the local again for each access.
class SavedSwitch {
    gate::Reader reader;
    Word id;

  public:
    SavedSwitch(const gate::Reader &live, Word button) : reader(live), id(button) {}
    bool read() const {
        const int value = reader.variable(id, 1);
        require(value == 0 || value == 1, "unexpected saved latch");
        return value == 1;
    }
    void unlock() const {
        require(!read(), "switch already open");
        const double opened = 1;
        std::memcpy(static_cast<char *>(reader.live(id, 1)) + 8, &opened, sizeof(opened));
        require(read(), "latch write failed");
    }
};
} // namespace bridge::native
