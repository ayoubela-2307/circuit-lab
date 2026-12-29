package redstonelab.mixin;

import net.minecraft.world.level.block.Block;
import net.minecraft.world.ticks.LevelTicks;
import net.minecraft.world.ticks.ScheduledTick;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;
import redstonelab.trace.Trace;

/** Tick requests. The game ignores duplicates: a request is therefore not always followed by a "ran". */
@Mixin(LevelTicks.class)
abstract class LevelTicksMixin {
    @Inject(method = "schedule", at = @At("HEAD"))
    private void redstonelab$scheduled(ScheduledTick<?> tick, CallbackInfo info) {
        if (Trace.active() && tick.type() instanceof Block block) {
            Trace.recordScheduled(this, tick, block);
        }
    }
}
