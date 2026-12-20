"""Offline quest codec check. Game code stays on the owner's machine.

The VM is recreated for each operation. Only relevant executable pages from
the pinned installation and synthetic quest data enter the emulator. No
filesystem, player profile, or active game process is exposed to it.
"""

import hashlib
import struct

from unicorn import UC_ARCH_X86, UC_HOOK_CODE, UC_MODE_64, Uc
from unicorn.x86_const import (
    UC_X86_REG_R8,
    UC_X86_REG_RAX,
    UC_X86_REG_RCX,
    UC_X86_REG_RDX,
    UC_X86_REG_RIP,
    UC_X86_REG_RSP,
)

HASH = "b7be7e6ebe9424f6fdf274f5e7a59372de103e043ab5b66c60e021c0c89df457"
SIZE = 0x1466EAF40
SAVE = 0x1466EBD30
LOAD = 0x1466EB6D0
MANAGER = 0x100000
QUEST = 0x101000
SCRIPT = 0x102000
LOCALS = 0x103000
NODES = 0x110000
BUFFER = 0x140000
STACK = 0x15FE08
STOP = 0x15FF00
THREAD = 0x160000
COPY = 0x140DFDD50
CURSOR = MANAGER + 0x28
SLOTS = 1806


def u64(n):
    return struct.pack("<Q", n)


class QuestCodec:
    def __init__(self, exe, values, reverse=False):
        if hashlib.sha256(exe).hexdigest() != HASH or len(values) != SLOTS:
            raise ValueError("Unexpected game build or slot count")
        table = 0x1486352F0 + 8 * 0x13 - 0x140000000 - 0x1600
        if struct.unpack_from("<3Q", exe, table) != (SIZE, SAVE, LOAD):
            raise ValueError("Quest vtable changed")
        self.cpu = Uc(UC_ARCH_X86, UC_MODE_64)
        self.map_code(exe)
        self.cpu.mem_map(MANAGER, 0x61000)
        for page in [0x149482000, 0x14941F000, 0x148FAF000, 0x146D96000, COPY & ~4095]:
            self.cpu.mem_map(page, 4096)
        write = self.cpu.mem_write
        write(0x149482E80, u64(MANAGER))
        write(0x14941F740, u64(MANAGER + 0x200))
        write(0x146D96C40, u64(THREAD))
        write(MANAGER + 0xF8, b"\x75")
        write(CURSOR, u64(BUFFER))
        write(QUEST + 0xB0, u64(LOCALS))
        write(LOCALS, u64(SCRIPT))
        write(LOCALS + 0x18, u64(NODES))
        self.rows = []
        for i, value in enumerate(values):
            idx = SLOTS - 1 - i if reverse else i
            node = NODES + 48 * idx
            following = node + 48 if idx + 1 < SLOTS else 0
            self.rows.append(node + 24)
            write(node, struct.pack("<QQI4xd", node + 16, following, i + 1, value))
        for address in (THREAD, COPY):
            self.cpu.hook_add(UC_HOOK_CODE, self.service, begin=address, end=address)

    def map_code(self, exe):
        # .text starts at VA 140001000 and file offset 600.
        for va in (
            0x146611000,
            0x14662F000,
            0x146630000,
            0x146631000,
            0x1466EA000,
            0x1466EB000,
            0x146711000,
            0x14671A000,
            0x14671D000,
        ):
            offset = va - 0x140000000 - 0xA00
            self.cpu.mem_map(va, 4096)
            self.cpu.mem_write(va, exe[offset : offset + 4096])

    def ptr(self, addr):
        return struct.unpack("<Q", self.cpu.mem_read(addr, 8))[0]

    def service(self, cpu, pc, _size, _user):
        if pc == THREAD:
            cpu.reg_write(UC_X86_REG_RAX, 1)
        else:
            dst = cpu.reg_read(UC_X86_REG_RCX)
            src = cpu.reg_read(UC_X86_REG_RDX)
            size = cpu.reg_read(UC_X86_REG_R8)
            if size not in (1, 2, 4, 8):
                raise ValueError("Unexpected numeric copy size")
            cpu.mem_write(dst, bytes(cpu.mem_read(src, size)))
            cpu.reg_write(UC_X86_REG_RAX, dst)
        sp = cpu.reg_read(UC_X86_REG_RSP)
        cpu.reg_write(UC_X86_REG_RIP, self.ptr(sp))
        cpu.reg_write(UC_X86_REG_RSP, sp + 8)

    def invoke(self, method):
        self.cpu.mem_write(STACK, u64(STOP))
        self.cpu.reg_write(UC_X86_REG_RSP, STACK)
        self.cpu.reg_write(UC_X86_REG_RCX, QUEST)
        self.cpu.reg_write(UC_X86_REG_RDX, 0x08000000)
        self.cpu.reg_write(UC_X86_REG_R8, 0)
        self.cpu.emu_start(method, STOP, timeout=10000000, count=25000000)
        if self.cpu.reg_read(UC_X86_REG_RIP) != STOP:
            raise ValueError("Quest operation did not return")

    def save(self):
        self.invoke(SIZE)
        size = self.cpu.reg_read(UC_X86_REG_RAX) & 0xFFFF
        self.invoke(SAVE)
        if self.ptr(CURSOR) != BUFFER + size:
            raise ValueError("GetSaveSize and SaveGame differ")
        return bytes(self.cpu.mem_read(BUFFER, size))

    def load(self, serialized):
        self.cpu.mem_write(BUFFER, serialized)
        self.invoke(LOAD)
        if self.ptr(CURSOR) != BUFFER + len(serialized):
            raise ValueError("LoadGame did not consume the quest record")
        return [
            struct.unpack("<d", self.cpu.mem_read(addr, 8))[0] for addr in self.rows
        ]
