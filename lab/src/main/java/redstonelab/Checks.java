package redstonelab;

import net.minecraft.commands.arguments.blocks.BlockStateParser;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.Container;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.block.entity.HopperBlockEntity;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.properties.Property;
import redstonelab.trace.Activity;

import java.util.Map;
import java.util.stream.Collectors;

/** The checks of a scenario, at the present moment. Null means “as expected”. */
final class Checks {
    private Checks() {
    }

    static Circuit.Difference failure(Job.Step step, Circuit circuit, ServerLevel level, BlockPos origin,
                                      Activity activity) throws InvalidCase {
        return switch (step.expect()) {
            case "rest" -> circuit.firstDifference(origin, activity);
            case "calm" -> activity.quietTicks() > 0 ? null : new Circuit.Difference(
                    circuit.toDeclared(origin, activity.lastPos()), "no change",
                    BlockStateParser.serialize(circuit.declared(activity.lastState())));
            default -> atPort(step, circuit, level, circuit.port(step), circuit.toWorld(origin, circuit.port(step)));
        };
    }

    private static Circuit.Difference atPort(Job.Step step, Circuit circuit, ServerLevel level, BlockPos port,
                                             BlockPos pos) throws InvalidCase {
        BlockState state = circuit.declared(level.getBlockState(pos));
        return switch (step.expect()) {
            case "state", "period" -> matches(state, step.props()) ? null
                    : new Circuit.Difference(port, describe(step.props()), BlockStateParser.serialize(state));
            case "block" -> {
                String actual = BuiltInRegistries.BLOCK.getKey(state.getBlock()).toString();
                yield actual.equals(step.block()) ? null : new Circuit.Difference(port, step.block(), actual);
            }
            case "signal" -> {
                int actual = level.getBestNeighborSignal(pos);
                yield actual == step.power() ? null
                        : new Circuit.Difference(port, "signal " + step.power(), "signal " + actual);
            }
            case "items" -> items(step, level, port, pos, state);
            default -> throw new IllegalStateException(step.expect());
        };
    }

    private static Circuit.Difference items(Job.Step step, ServerLevel level, BlockPos port, BlockPos pos,
                                            BlockState state) throws InvalidCase {
        String expected = step.count() + " × " + step.item();
        Container container = HopperBlockEntity.getContainerAt(level, pos);
        if (container == null) {
            return new Circuit.Difference(port, expected, "no container: " + BlockStateParser.serialize(state));
        }
        ItemStack wanted = Contents.stack(step.item(), 1, level, step.index(), null);
        int actual = 0;
        for (int slot = 0; slot < container.getContainerSize(); slot++) {
            ItemStack stack = container.getItem(slot);
            if (ItemStack.isSameItemSameComponents(stack, wanted)) {
                actual += stack.getCount();
            }
        }
        return actual == step.count() ? null
                : new Circuit.Difference(port, expected, actual + " × " + step.item());
    }

    private static boolean matches(BlockState state, Map<String, String> props) {
        for (Map.Entry<String, String> wanted : props.entrySet()) {
            Property<?> property = state.getBlock().getStateDefinition().getProperty(wanted.getKey());
            if (property == null || !valueName(state, property).equals(wanted.getValue())) {
                return false;
            }
        }
        return true;
    }

    private static <T extends Comparable<T>> String valueName(BlockState state, Property<T> property) {
        return property.getName(state.getValue(property));
    }

    private static String describe(Map<String, String> props) {
        return props.entrySet().stream().map(e -> e.getKey() + "=" + e.getValue()).collect(Collectors.joining(","));
    }
}
