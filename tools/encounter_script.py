"""Compile the selected MOO group to native, persistent actor commands."""

import keyhole_script as tes

FIRST = 0x01000F60


class Commands:
    # The plate has seven existing references. Bind loot at 8 and 9,
    # then all actors in marker order starting at reference 10.
    def __init__(self, count, boss_index, key, loot):
        if (count, key) not in ((7, 0x01000F40), (4, 0x01000F41)) or loot != 0x98496:
            raise ValueError("Unexpected encounter loot")
        if not 0 <= boss_index < count:
            raise ValueError("Missing boss")
        self.references = [key, loot, *range(FIRST, FIRST + count)]
        self.members = range(10, 10 + count)
        self.boss = 10 + boss_index

    def spawn(self):
        # Stock SCPT examples 00093F14 (Enable) and 00080547 (AddItem).
        enables = [tes.cmd(0x1021, target=i) for i in self.members]
        grants = [
            tes.cmd(0x1002, tes.args(tes.ref(item), tes.number(1)), self.boss)
            for item in (8, 9)
        ]
        return enables + grants

    def engage(self):
        # Allow one MOO timer interval for 3D creation. SCRO 3 is the player.
        return [tes.cmd(0x1016, tes.args(tes.ref(3)), i) for i in self.members]

    def living(self):
        # Specialize the token scan to the exact group of private actor IDs.
        # An absent or disabled actor must never count as a kill.
        return tes.lit(len(self.members)) + b"".join(
            tes.expr(0x102E, target=i) + b" -" for i in self.members
        )
