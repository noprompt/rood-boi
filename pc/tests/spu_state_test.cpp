// A state load puts the sound RAM and the voices back from the state and starts the reverb histories again: the loaded core renders what a fresh core loaded from the
// same state renders, whatever its reverbs had processed before (the histories are cleared only when something was processed since: SPUCore::Reset, the reverbs' dirty flags).
#include <algorithm>
#include <cassert>
#include <cstddef>
#include <cstdlib>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <new>
#include <vector>
#include "PsyX_SPUCore.h"
#include "PsyX/PsyX_public.h"

PsyX_SfxOverrideFn g_PsyX_SfxOverride = nullptr; // (the core's hook: none)

using namespace PsyX;

// (the Ideal and Reference renderers run through the double-precision path, whose reverbs are the ones with histories of their own)
static void drive(SPUCore& spu, std::vector<double>& out, int frames)
{
    out.assign((size_t)frames * 2, 0);
    spu.RenderFramesDouble(out.data(), frames);
}

// The same sounds in cores that lie in memory used before for different things are the same state, byte for byte: what lies in the gaps between a
// structure's members is no part of it.
static void same_bytes()
{
    alignas(SPUCore) static uint8_t memory[2][sizeof(SPUCore)];
    std::vector<uint8_t> state[2];
    for (int i = 0; i < 2; i++) {
        memset(memory[i], i ? 0x5a : 0xc3, sizeof memory[i]);
        SPUCore* spu = new (memory[i]) SPUCore;
        spu->Reset();
        spu->InitMalloc(8, 0x1000);
        spu->Malloc(0x100);
        spu->SaveState(state[i]);
        spu->~SPUCore();
    }
    assert(state[0] == state[1]);
}

// A voice's borrowed samples are an address of the process that saved the state: a state holding one is loaded without it, and never saved with one.
static void no_address()
{
    static SPUCore spu;
    spu.Reset();
    std::vector<uint8_t> state, again;
    spu.SaveState(state);
    const size_t at = 2 * sizeof(uint32_t) + SPUCore::RamSize() + offsetof(SPUVoiceState, ovrPcm);
    const uintptr_t elsewhere = 0x10;
    const uint32_t count = 1000;
    std::vector<uint8_t> foreign = state;
    memcpy(&foreign[at], &elsewhere, sizeof elsewhere);
    memcpy(&foreign[at + offsetof(SPUVoiceState, ovrCount) - offsetof(SPUVoiceState, ovrPcm)], &count, sizeof count);
    assert(spu.LoadState(foreign.data(), foreign.size()));
    spu.SaveState(again);
    for (size_t i = 0; i < sizeof elsewhere; i++)
        assert(!again[at + i]);
    std::vector<double> out;
    drive(spu, out, 1000);
}

int main()
{
    same_bytes();
    no_address();
    for (int mode = 0; mode < 3; mode++) {
        for (int preset : { SPU_REV_MODE_STUDIO_C, SPU_REV_MODE_HALL }) {
            static SPUCore a, b;
            a.Reset();
            b.Reset();
            a.SetRenderer((RendererMode)mode);
            b.SetRenderer((RendererMode)mode);
            uint8_t data[0x4000];
            uint32_t seed = 12345u + (uint32_t)preset;
            for (uint8_t& byte : data)
                seed = seed * 1664525u + 1013904223u, byte = (uint8_t)(seed >> 24);
            for (int i = 0; i < 0x4000; i += 16)
                data[i] = 0x02, data[i + 1] = 0; // (no loop or end flags: the voice plays on)
            a.SetTransferMode(TransferMode::ManualWrite);
            a.SetTransferStartAddr(0x1000);
            a.Write(data, sizeof data);
            SpuReverbAttr attr;
            memset(&attr, 0, sizeof attr);
            attr.mask = SPU_REV_MODE;
            attr.mode = preset;
            a.SetReverbModeParam(attr);
            a.SetReverbMasterEnable(true);
            a.SetVoiceReverbSend(1, true);
            a.SetVoiceStartAddr(0, 0x1000);
            a.SetVoicePitch(0, 0x1000);
            a.SetVoiceVolume(0, 0x3000, 0x3000);
            a.SetMasterVolume(0x3fff, 0x3fff);
            a.SetKey(SPU_ON_ENV_OFF, 1);
            std::vector<double> out, from_dirty, from_fresh;
            drive(a, out, 4000); // the reverbs process
            std::vector<uint8_t> state;
            a.SaveState(state);
            drive(a, out, 3000); // their histories hold more than the state's moment
            assert(a.LoadState(state.data(), state.size()));
            assert(b.LoadState(state.data(), state.size()));
            drive(a, from_dirty, 3000);
            drive(b, from_fresh, 3000);
            assert(from_dirty == from_fresh);
            bool sound = false;
            for (double v : from_fresh)
                sound |= v != 0;
            assert(sound);
            std::vector<uint8_t> after_a, after_b;
            a.SaveState(after_a);
            b.SaveState(after_b);
            assert(after_a == after_b);
        }
    }
    puts("spu_state_test: ok");
    return 0;
}
