package redstonelab.mixin;

import net.minecraft.core.BlockPos;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.entity.BlockEntity;
import org.spongepowered.asm.mixin.Final;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;
import redstonelab.trace.Activity;

/** Items moving between containers change no block state: they are seen here. */
@Mixin(BlockEntity.class)
abstract class BlockEntityMixin {
    @Shadow
    protected Level level;

    @Shadow
    @Final
    protected BlockPos worldPosition;

    @Inject(method = "setChanged()V", at = @At("HEAD"))
    private void redstonelab$contents(CallbackInfo info) {
        if (level != null) {
            Activity.changed(level, worldPosition, null);
        }
    }
}
