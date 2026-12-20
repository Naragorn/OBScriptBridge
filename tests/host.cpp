#include "host_slots.hpp"
#include "suite.hpp"
#include <iostream>

int main(int argc, char **argv) {
    if (argc != 2)
        return 2;
    try {
        bridge::HostSlots slots;
        bridge::suite(argv[1], 0, 0, 0, slots);
        return 0;
    } catch (const std::exception &e) {
        std::cerr << e.what() << "\n";
        return 1;
    }
}
