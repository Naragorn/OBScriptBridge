#pragma once
#include "vm.hpp"
#include <filesystem>

namespace bridge {
std::string hashFile(const std::filesystem::path &, std::size_t limit);
void suite(const std::filesystem::path &, Word pid, Word runtime, Word message);
} // namespace bridge
