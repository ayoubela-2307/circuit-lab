package redstonelab;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import net.minecraft.SharedConstants;
import net.minecraft.commands.arguments.blocks.BlockStateParser;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.Items;
import net.minecraft.world.level.EmptyBlockGetter;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.EntityBlock;
import net.minecraft.world.level.block.Fallable;
import net.minecraft.world.level.block.Rotation;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.properties.BlockStateProperties;
import net.minecraft.world.level.block.state.properties.Property;
import net.minecraft.world.level.material.PushReaction;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.function.Predicate;
import java.util.stream.Stream;

/** What the game knows about its blocks, written for redkit: properties, contents, items, rotations and behaviours. */
final class Registry {
    private Registry() {
    }

    static void write(Path file) throws IOException {
        JsonObject root = new JsonObject();
        root.addProperty("game_version", SharedConstants.getCurrentVersion().name());
        root.addProperty("data_version", SharedConstants.getCurrentVersion().dataVersion().version());
        JsonObject blocks = new JsonObject();
        for (Block block : BuiltInRegistries.BLOCK) {
            blocks.add(name(block), describe(block));
        }
        root.add("blocks", blocks);
        root.add("walls", named(Registry::movesAsWall));
        root.add("fixed", named(Registry::staysPut));
        root.add("sources", named(BlockState::isSignalSource));
        root.add("conductors", named(state -> state.isRedstoneConductor(EmptyBlockGetter.INSTANCE, BlockPos.ZERO)));
        JsonObject rotated = new JsonObject();
        for (Rotation rotation : Rotation.values()) {
            if (rotation != Rotation.NONE) {
                rotated.add(String.valueOf(rotation.ordinal() * 90), rotated(rotation));
            }
        }
        root.add("rotated", rotated);
        Files.writeString(file, root.toString());
    }

    private static String name(Block block) {
        return BuiltInRegistries.BLOCK.getKey(block).toString();
    }

    /** The blocks that, in their default state, fit this description. */
    private static JsonArray named(Predicate<BlockState> wanted) {
        JsonArray names = new JsonArray();
        BuiltInRegistries.BLOCK.stream().filter(block -> wanted.test(block.defaultBlockState()))
                .forEach(block -> names.add(name(block)));
        return names;
    }

    private static JsonObject describe(Block block) {
        BlockState state = block.defaultBlockState();
        JsonObject properties = new JsonObject();
        JsonObject defaults = new JsonObject();
        for (Property<?> property : block.getStateDefinition().getProperties()) {
            properties.add(property.getName(), values(property));
            defaults.addProperty(property.getName(), value(state, property));
        }
        BlockEntity entity = block instanceof EntityBlock holder ? holder.newBlockEntity(BlockPos.ZERO, state) : null;
        Item item = block.asItem();
        JsonObject json = new JsonObject();
        json.add("properties", properties);
        json.add("default", defaults);
        json.addProperty("entity", entity == null ? null
                : BuiltInRegistries.BLOCK_ENTITY_TYPE.getKey(entity.getType()).toString());
        json.addProperty("item", item == Items.AIR ? null : BuiltInRegistries.ITEM.getKey(item).toString());
        return json;
    }

    /** Full and opaque, a piston pushes and pulls it alone, it does not fall and power does nothing to it. */
    private static boolean movesAsWall(BlockState state) {
        return state.isSolidRender() && state.isRedstoneConductor(EmptyBlockGetter.INSTANCE, BlockPos.ZERO)
                && state.getPistonPushReaction() == PushReaction.PUSH_PULL
                && state.getDestroySpeed(EmptyBlockGetter.INSTANCE, BlockPos.ZERO) >= 0
                && !state.hasBlockEntity() && !state.isSignalSource() && !(state.getBlock() instanceof Fallable)
                && Stream.of(BlockStateProperties.POWERED, BlockStateProperties.LIT, BlockStateProperties.UNSTABLE)
                        .noneMatch(state::hasProperty);
    }

    /** A piston stops against it, breaks it, or finds only air. A retracted piston can itself be pushed. */
    private static boolean staysPut(BlockState state) {
        if (state.isAir() || state.hasBlockEntity()) {
            return true;
        }
        PushReaction reaction = state.getPistonPushReaction();
        return !state.is(Blocks.PISTON) && !state.is(Blocks.STICKY_PISTON)
                && (reaction == PushReaction.IMMOVEABLE || reaction == PushReaction.POPPED
                || state.getDestroySpeed(EmptyBlockGetter.INSTANCE, BlockPos.ZERO) < 0);
    }

    private static <T extends Comparable<T>> JsonArray values(Property<T> property) {
        JsonArray values = new JsonArray();
        property.getPossibleValues().forEach(value -> values.add(property.getName(value)));
        return values;
    }

    private static <T extends Comparable<T>> String value(BlockState state, Property<T> property) {
        return property.getName(state.getValue(property));
    }

    /** Only the states this rotation changes. */
    private static JsonObject rotated(Rotation rotation) {
        JsonObject json = new JsonObject();
        for (BlockState state : Block.BLOCK_STATE_REGISTRY) {
            BlockState turned = state.rotate(rotation);
            if (turned != state) {
                json.addProperty(BlockStateParser.serialize(state), BlockStateParser.serialize(turned));
            }
        }
        return json;
    }
}
