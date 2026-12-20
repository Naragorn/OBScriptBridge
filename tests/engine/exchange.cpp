#include "host_slots.hpp"
#include "trial.hpp"
#include <fstream>
#include <iostream>

using namespace bridge;
using namespace bridge::persistence;
struct Offline {
    Image data{};
    Image read() const { return data; }
    void replace(const Image &value) { data = value; }
};

int main(int argc, char **argv) {
    if (argc != 3)
        return 2;
    try {
        std::ifstream input(argv[1], std::ios::binary);
        std::array<std::uint8_t, 568> raw{};
        require(bool(input.read(reinterpret_cast<char *>(raw.data()), raw.size())), "missing pair");
        Offline bank;
        require(bool(std::cin.read(reinterpret_cast<char *>(bank.data.data()), sizeof(bank.data))),
                "missing image");
        HostSlots slots;
        std::string command(argv[2]);
        auto action = trialAction(command);
        auto result = trial(parse(raw), slots, bank, action);
        if (action == Action::query)
            std::cout << result << "\n";
        else
            std::cout.write(reinterpret_cast<const char *>(bank.data.data()), sizeof(bank.data));
    } catch (const std::exception &error) {
        std::cerr << error.what() << "\n";
        return 1;
    }
}
