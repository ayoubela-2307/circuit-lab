package redstonelab;

import net.minecraft.commands.arguments.blocks.BlockStateParser;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.Container;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.ButtonBlock;
import net.minecraft.world.level.block.CropBlock;
import net.minecraft.world.level.block.LeverBlock;
import net.minecraft.world.level.block.entity.HopperBlockEntity;
import net.minecraft.world.level.block.state.BlockState;

/** The gestures of a scenario. Each method returns null if the gesture took place, else the reason. */
final class Actions {
    private static final int GROWTH_TRIES = 1000;

    private Actions() {
    }

    static String run(Job.Step step, Circuit circuit, ServerLevel level, BlockPos origin) throws InvalidCase {
        BlockPos pos = circuit.toWorld(origin, circuit.port(step));
        return switch (step.action()) {
            case "pull" -> pull(level, pos);
            case "press" -> press(level, pos);
            case "set" -> set(level, pos, circuit.placed(circuit.state(step)));
            case "remove" -> remove(level, pos);
            case "insert" -> insert(level, pos, Contents.stack(step.item(), 1, level, step.index(), null), step.count());
            case "grow" -> grow(level, pos);
            default -> throw new IllegalStateException(step.action());
        };
    }

    private static String pull(ServerLevel level, BlockPos pos) {
        BlockState state = level.getBlockState(pos);
        if (!(state.getBlock() instanceof LeverBlock lever)) {
            return "no lever: " + BlockStateParser.serialize(state);
        }
        lever.pull(state, level, pos, null);
        return null;
    }

    private static String press(ServerLevel level, BlockPos pos) {
        BlockState state = level.getBlockState(pos);
        if (!(state.getBlock() instanceof ButtonBlock button)) {
            return "no button: " + BlockStateParser.serialize(state);
        }
        // As for a player, pressing a button that is already down does nothing.
        if (!state.getValue(ButtonBlock.POWERED)) {
            button.press(state, level, pos, null);
        }
        return null;
    }

    private static String set(ServerLevel level, BlockPos pos, BlockState state) {
        if (!state.canSurvive(level, pos)) {
            return "no support for " + BlockStateParser.serialize(state);
        }
        level.setBlock(pos, state, Block.UPDATE_ALL);
        return null;
    }

    private static String remove(ServerLevel level, BlockPos pos) {
        if (level.getBlockState(pos).isAir()) {
            return "the cell is already empty";
        }
        level.removeBlock(pos, false);
        return null;
    }

    private static String insert(ServerLevel level, BlockPos pos, ItemStack item, int count) {
        Container container = HopperBlockEntity.getContainerAt(level, pos);
        if (container == null) {
            return "no container: " + BlockStateParser.serialize(level.getBlockState(pos));
        }
        int left = count;
        while (left > 0) {
            int size = Math.min(left, item.getMaxStackSize());
            int refused = HopperBlockEntity.addItem(null, container, item.copyWithCount(size), Direction.UP).getCount();
            left -= size - refused;
            if (refused > 0) {
                return left + " items out of " + count + " do not fit";
            }
        }
        return null;
    }

    /** Replays natural growth until a new block, or until the plant is ripe. */
    private static String grow(ServerLevel level, BlockPos pos) {
        BlockState before = level.getBlockState(pos);
        BlockState above = level.getBlockState(pos.above());
        for (int i = 0; i < GROWTH_TRIES; i++) {
            BlockState state = level.getBlockState(pos);
            if (!state.isRandomlyTicking()) {
                break;
            }
            state.randomTick(level, pos, level.getRandom());
            state = level.getBlockState(pos);
            if (state.getBlock() != before.getBlock() || level.getBlockState(pos.above()) != above
                    || state.getBlock() instanceof CropBlock crop && crop.isMaxAge(state)) {
                return null;
            }
        }
        // Some plants, like nether wart, simply stop growing once ripe.
        return level.getBlockState(pos) != before ? null : "nothing grows: " + BlockStateParser.serialize(before);
    }
}
