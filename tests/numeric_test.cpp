#include "chain_numbers.hpp"
#include <cassert>
#include <limits>
using namespace bridge;
using namespace bridge::chain;
template <class F> void reject(F attempt) {
    try {
        attempt();
    } catch (const Error &) {
        return;
    }
    throw std::runtime_error("invalid numeric operation accepted");
}
int main() {
    assert(localInteger(2500.0 * 2500.0) == 6250000);
    assert(localInteger(-1.5) == -1 && localInteger(6.999) == 6);
    assert(rangeDraw(3, 3, 0.5) == 3 && rangeDraw(6, 2, 0.25) == 3);
    assert(localInteger(rangeDraw(3, 6.999, 0.5)) == 4);
    assert(localInteger(rangeDraw(3, 6.999, 1074010326 / 4294967296.0)) == 4);
    assert(localInteger(rangeDraw(3, 6.999, 0.999)) == 6);
    reject([] { rangeDraw(3, 4, 1); });
    reject([] { rangeDraw(3, 4, -1); });
    reject([] { localInteger(std::numeric_limits<double>::quiet_NaN()); });
    reject([] { localInteger(2147483648.0); });
    reject([] { localInteger(-2147483649.0); });
    reject([] { rangeDraw(0, std::numeric_limits<double>::infinity(), 0.5); });
    Reader a{{}};
    assert(classic('/', 5, 2, a) == 2.5);
    reject([&] { classic('/', 1, 0, a); });
    const std::uint8_t fractional[] = {'0', '.', '9', '9', '9', ' ', '+'};
    Reader digits{fractional};
    assert(decimal(digits) > 0.9989 && digits.byte() == ' ');
    const std::uint8_t bad[] = {'0', '.'};
    reject([&] {
        Reader r{bad};
        decimal(r);
    });
    const std::uint8_t literal[]{0, 0, 0, 0, 0, 0, 8, 64};
    Reader raw{literal};
    assert(real(raw) == 3.0);
    reject([&] { real(raw); });
}
