#include "live.hpp"
#include <cassert>
#include <string>
int main() {
    // Each observed value is keyed by the test's actual selected roots.
    std::string sequence;
    std::string outputs;
    for (const auto &step : liveSteps) {
        sequence += std::string(step.name) + step.terrain + step.events + " ";
        assert(step.direction <= 2 && step.x <= 29 && step.y <= 29);
        auto clear = [&](int x, int y) {
            if (step.terrain == 'S' || x >= 30 || y >= 30)
                return true;
            if (step.terrain == 'A' && x == 28 && y == 29 && step.aValue != 0)
                return false;
            if (step.events == 'B' && x == 29 && y == 29 && step.bValue != 0)
                return false;
            return true;
        };
        bool value = step.direction == 0   ? clear(step.x, step.y)
                     : step.direction == 1 ? clear(step.x - 1, step.y) && clear(step.x + 1, step.y)
                                           : clear(step.x, step.y - 1) && clear(step.x, step.y + 1);
        outputs += value ? '1' : '0';
    }
    assert(sequence == "clearAB terrainAB replaceCB eventAB replaceEventAC smallerSB firstAB "
                       "bothCB secondAB both2AC clearedAB recheckAB ");
    assert(outputs == "101011010111");
    assert(liveSteps[1].aValue == 7.5 && liveSteps[3].bValue == -2.25);
    assert(liveSteps[10].aValue == 0 && liveSteps[10].bValue == 0);
    assert(!validGrid(0, 0) && !validGrid(31, 0) && !validGrid(30, 1));
    assert(validGrid(5, 1) && validGrid(30, 0) && validGrid(1, 0));
}
