package redstonelab;

import net.minecraft.core.BlockPos;

/** A case that cannot be placed or run as it is written. */
final class InvalidCase extends Exception {
    final Integer step;
    final BlockPos pos;
    final String expected;
    final String actual;

    InvalidCase(Integer step, BlockPos pos, String expected, String actual) {
        super(expected + ": " + actual);
        this.step = step;
        this.pos = pos;
        this.expected = expected;
        this.actual = actual;
    }
}
