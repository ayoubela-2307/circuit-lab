# Ticks

Delays are in game ticks: 20 per second. One repeater notch is worth 2. In the game's code: `RepeaterBlock`, `DiodeBlock`, `RedstoneTorchBlock`, `RedstoneLampBlock`, `ButtonBlock`, `LevelTicks`.

## Repeater

- **It delays by 2, 4, 6 or 8 ticks**, both when turning on and when turning off. [trial: repeater-1, repeater-2, repeater-3, repeater-4]
- **It stretches a pulse shorter than its delay.** 2 ticks enter a repeater set to 8: 8 come out, 8 ticks later. [trial: repeater-stretches]
- **A gap of 2 ticks is lost between two adjacent repeaters**: the second stays on. Leave at least 4 ticks between two pulses. [trial: short-gap]
- **Powered from the side by another repeater, it locks.** It keeps its output, on or off, whatever its input does. It is a one-bit memory. [trial: repeater-lock]

## The rest

- **A torch does the opposite of the block that holds it, 2 ticks after it.** [trial: torch]
- **A lamp lights at once and turns off 4 ticks later.** Wait for those 4 ticks before reading a display. [trial: lamp-off]
- **A stone button holds for 20 ticks, a wooden button for 30.** If the circuit needs more, stretch the pulse. [trial: buttons]

A wire has no delay: only components count. The delay of a line is the sum of its repeaters.
