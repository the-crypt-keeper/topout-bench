// The browser's handle on nes-py's emulator core: the same C++ the Python package wraps, with the few calls a replay
// needs. Mirrors nes_py/_native.pyx: frame_advance writes controller 0 and steps one frame.
#include <cstdint>
#include <string>
#include "nes_emu/emulator.hpp"

using NES::Emulator;

extern "C" {
Emulator* nes_new(const char* rom_path) { return new Emulator(std::string(rom_path)); }
void nes_free(Emulator* e) { delete e; }
void nes_reset(Emulator* e) { e->reset(); }
void nes_frame_advance(Emulator* e, int buttons) { e->get_controller(0)[0] = static_cast<NES::NES_Byte>(buttons); e->step(); }
void nes_backup(Emulator* e) { e->backup(); }
void nes_restore(Emulator* e) { e->restore(); }
uint8_t* nes_ram(Emulator* e) { return e->get_memory_buffer(); }          // 0x800 bytes
uint32_t* nes_screen(Emulator* e) { return e->get_screen_buffer(); }      // 256 x 240, 0x00RRGGBB
Emulator::Snapshot* nes_snapshot(Emulator* e) { return e->create_snapshot(); }
void nes_load(Emulator* e, Emulator::Snapshot* s) { e->load_snapshot(s); }
void nes_snapshot_free(Emulator::Snapshot* s) { delete s; }
}
