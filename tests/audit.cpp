#include "binding_audit.hpp"
#include "dispatch.hpp"
#include "host_slots.hpp"
#include "suite.hpp"
#include <iomanip>
#include <iostream>

int main(int argc, char **argv) {
    if (argc != 2)
        return 2;
    try {
        bridge::audit::bindings(argv[1]);
        bridge::HostSlots slots;
        bridge::suite(argv[1], 0, 0, 0, slots, nullptr);
        for (const auto &[key, stats] : bridge::audit::traces) {
            std::cout << key.first << " " << std::hex << std::setfill('0');
            for (auto byte : key.second)
                std::cout << std::setw(2) << +byte;
            std::cout << std::dec << " " << stats.entries;
            for (auto [offset, count] : stats.offsets)
                std::cout << " " << offset << ":" << count;
            std::cout << "\n";
        }
        return std::cout.flush() ? 0 : 1;
    } catch (const std::exception &error) {
        std::cerr << error.what() << "\n";
        return 1;
    }
}
