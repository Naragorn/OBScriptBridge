#include "world_request.hpp"
#include <cassert>

int main() {
    using bridge::world::seedFrom;
    assert(seedFrom("build 1871", 1) == 1871);
    assert(seedFrom("build 66468", 1) == 66468);
    assert(seedFrom("build 4294967295", 1) == 0xffffffffu);
    auto refuse = [](std::string_view text, unsigned step) {
        try {
            seedFrom(text, step);
        } catch (const bridge::Error &) {
            return;
        }
        assert(false);
    };
    for (auto invalid :
         {"build", "build ", "build 0", "build -42", "build 1 ", "build +1", "build 01",
          "build 4294967296", "build 5522 inspect", "inspect", "build  12"}) {
        refuse(invalid, 1);
    }
    refuse("build 1871", 2);
}
