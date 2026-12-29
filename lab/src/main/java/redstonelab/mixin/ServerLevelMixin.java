package redstonelab.mixin;

import net.minecraft.core.BlockPos;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.BlockEventData;
import net.minecraft.world.level.block.Block;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;
import redstonelab.trace.Trace;

@Mixin(ServerLevel.class)
abstract class ServerLevelMixin {
    @Inject(method = "tickBlock", at = @At("HEAD"))
    private void redstonelab$ran(BlockPos pos, Block block, CallbackInfo info) {
        if (Trace.active()) {
            Trace.record(this, pos, "ran", json -> json.addProperty("block", Trace.describe(block)));
        }
    }

    @Inject(method = "doBlockEvent", at = @At("HEAD"))
    private void redstonelab$blockEvent(BlockEventData event, CallbackInfoReturnable<Boolean> info) {
        if (Trace.active()) {
            Trace.record(this, event.pos(), "block_event", json -> {
                json.addProperty("block", Trace.describe(event.block()));
                json.addProperty("a", event.paramA());
                json.addProperty("b", event.paramB());
            });
        }
    }
}
