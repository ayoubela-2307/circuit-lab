package redstonelab.mixin;

import net.minecraft.core.BlockPos;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.chunk.LevelChunk;
import org.spongepowered.asm.mixin.Final;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;
import redstonelab.trace.Activity;
import redstonelab.trace.Trace;

@Mixin(LevelChunk.class)
abstract class LevelChunkMixin {
    @Shadow
    @Final
    private Level level;

    @Inject(method = "setBlockState", at = @At("RETURN"))
    private void redstonelab$block(BlockPos pos, BlockState state, int flags,
                                   CallbackInfoReturnable<BlockState> info) {
        BlockState old = info.getReturnValue();
        if (old != null) {
            Activity.changed(level, pos, old);
        }
        if (Trace.active() && old != null) {
            Trace.record(level, pos, "block", json -> {
                json.addProperty("old", Trace.describe(old));
                json.addProperty("new", Trace.describe(state));
            });
        }
    }
}
