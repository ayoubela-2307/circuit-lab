package redstonelab.mixin;

import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.LevelAccessor;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.redstone.NeighborUpdater;
import net.minecraft.world.level.redstone.Orientation;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;
import redstonelab.trace.Trace;

/** Updates really run, not just queued. */
@Mixin(NeighborUpdater.class)
interface NeighborUpdaterMixin {
    @Inject(method = "executeUpdate", at = @At("HEAD"))
    private static void redstonelab$neighbor(Level level, BlockState state, BlockPos pos, Block source,
                                             Orientation orientation, boolean movedByPiston, CallbackInfo info) {
        if (Trace.active()) {
            Trace.record(level, pos, "neighbor", json -> {
                json.addProperty("block", Trace.describe(state));
                json.addProperty("source", Trace.describe(source));
            });
        }
    }

    @Inject(method = "executeShapeUpdate", at = @At("HEAD"))
    private static void redstonelab$shape(LevelAccessor level, Direction direction, BlockPos pos,
                                          BlockPos neighborPos, BlockState neighborState, int flags, int limit,
                                          CallbackInfo info) {
        if (Trace.active()) {
            Trace.record(level, pos, "shape", json -> {
                json.addProperty("from", direction.getSerializedName());
                json.addProperty("source", Trace.describe(neighborState));
            });
        }
    }
}
