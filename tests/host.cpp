#include "host_slots.hpp"
#include "suite.hpp"
#include "world_generation.hpp"
#include <cassert>
#include <iostream>

int main(int argc, char **argv) {
    if (argc != 2)
        return 2;
    try {
        bridge::HostSlots slots;
        bridge::world::Inputs inputs;
        bridge::suite(argv[1], 0, 0, 0, slots, &inputs);
        if (std::filesystem::exists(std::filesystem::path(argv[1]) / "rooms.bin")) {
            assert(inputs.raw.size() == 8419 && inputs.tunnel.size() == 593 &&
                   inputs.events.size() == 45);
            assert(inputs.payload.size() == 18436 && inputs.data.size() == 8007);
        } else {
            assert(inputs.raw.empty() && inputs.data.empty());
        }
        return 0;
    } catch (const std::exception &e) {
        std::cerr << e.what() << "\n";
        return 1;
    }
}
