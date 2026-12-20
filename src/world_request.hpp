#pragma once
#include "vm.hpp"
#include <charconv>
#include <string_view>

namespace bridge::world {
inline Word seedFrom(std::string_view command, unsigned step) {
    constexpr std::string_view prefix = "build ";
    require(step == 1 && command.starts_with(prefix), "build must be first");
    command.remove_prefix(prefix.size());
    require(!command.empty() && command.front() != '0', "expected a positive seed");
    Word seed{};
    auto end = command.data() + command.size();
    auto result = std::from_chars(command.data(), end, seed);
    require(result.ec == std::errc{} && result.ptr == end && seed, "invalid build seed");
    return seed;
}
} // namespace bridge::world
