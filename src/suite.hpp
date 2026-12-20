#pragma once
#include "vm.hpp"
#include <filesystem>

namespace bridge {
std::string hashFile(const std::filesystem::path &, std::size_t limit);
struct QuestSlots;
bool pairDigest(Bytes bytes);
namespace world {
struct Inputs;
}
void armTrial(const std::filesystem::path &root, world::Inputs &&inputs);
void suite(const std::filesystem::path &, Word pid, Word runtime, Word message, QuestSlots &,
           world::Inputs *inputs = nullptr);
} // namespace bridge
