#include "chain.hpp"
#include "host_slots.hpp"
#include <filesystem>
#include <fstream>
#include <iostream>

using namespace bridge;
namespace fs = std::filesystem;
static std::vector<std::uint8_t> read(const fs::path &path) {
    std::ifstream input(path, std::ios::binary);
    require(input.good(), "missing walk input");
    return {std::istreambuf_iterator<char>(input), {}};
}

int main(int argc, char **argv) {
    if (argc != 2)
        return 2;
    try {
        fs::path root = argv[1];
        auto raw = read(root / "pair.bin"), chainData = read(root / "chain.bin"),
             tunnel = read(root / "tunnel.bin"), events = read(root / "events.bin");
        auto pair = parse(raw);
        auto program = chain::decode(chainData, tunnel, events, pair);
        HostSlots host;
        std::string path;
        while (std::cin >> path) {
            chain::Case step{path, 0, 0, 0, 0};
            require(bool(std::cin >> step.x >> step.y >> step.roll >> step.secret),
                    "bad walk input");
            std::cout << chain::walk(program, pair, host, step) << "\n";
        }
    } catch (const std::exception &e) {
        std::cerr << e.what() << "\n";
        return 1;
    }
}
