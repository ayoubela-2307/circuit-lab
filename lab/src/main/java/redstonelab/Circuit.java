package redstonelab;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import com.mojang.brigadier.StringReader;
import com.mojang.brigadier.exceptions.CommandSyntaxException;
import net.minecraft.commands.arguments.blocks.BlockStateParser;
import net.minecraft.core.BlockPos;
import net.minecraft.core.HolderGetter;
import net.minecraft.core.Vec3i;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.nbt.NbtAccounter;
import net.minecraft.nbt.NbtIo;
import net.minecraft.nbt.NbtUtils;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.util.datafix.DataFixTypes;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.ChunkPos;
import net.minecraft.world.level.block.BaseRailBlock;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.DetectorRailBlock;
import net.minecraft.world.level.block.ObserverBlock;
import net.minecraft.world.level.block.Rotation;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.levelgen.structure.BoundingBox;
import net.minecraft.world.level.levelgen.structure.templatesystem.StructurePlaceSettings;
import net.minecraft.world.level.levelgen.structure.templatesystem.StructureTemplate;

import redstonelab.trace.Activity;

import java.io.IOException;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.stream.Collectors;

/** The blocks of a circuit, which can be placed at any origin. */
final class Circuit {
    /** Watched surroundings: a piston pushes 12 blocks at most, the rest of the circuit is closer. */
    private static final int MARGIN = 13;
    /** Like {@code /place template … strict}: neither update nor reaction of the components. */
    private static final int STRICT = Block.UPDATE_CLIENTS | Block.UPDATE_SKIP_ALL_SIDEEFFECTS;

    record Difference(BlockPos pos, String expected, String actual) {
    }

    /** {@code contents} is null for a block that holds nothing. */
    private record Placement(BlockPos pos, BlockState state, Contents contents) {
    }

    private final Map<String, BlockPos> ports;
    private final Map<Integer, BlockState> stepStates;
    private final Rotation rotation;
    private final Rotation inverse;
    /** Brings the corner of the turned circuit back to (0, 0, 0). */
    private final BlockPos shift;

    private final ServerLevel level;
    private final Vec3i size;
    private final List<Placement> placements;
    private final Set<BlockPos> declaredPositions;
    /** Placed by the game instead of the declared blocks, which remain what is expected; null without a file. */
    private final StructureTemplate template;

    private Circuit(ServerLevel level, Job.Case spec, List<Placement> placements,
                    Map<Integer, BlockState> stepStates, StructureTemplate template) {
        this.level = level;
        this.template = template;
        this.size = spec.size();
        this.placements = placements;
        this.declaredPositions = placements.stream().map(Placement::pos).collect(Collectors.toSet());
        this.ports = spec.ports();
        this.stepStates = stepStates;
        this.rotation = Rotation.values()[spec.location().rotation() / 90];
        this.inverse = Rotation.values()[(360 - spec.location().rotation()) % 360 / 90];
        BlockPos corner = new BlockPos(size.getX() - 1, 0, size.getZ() - 1).rotate(rotation);
        this.shift = new BlockPos(Math.max(0, -corner.getX()), 0, Math.max(0, -corner.getZ()));
    }

    static Circuit parse(Job.Case spec, ServerLevel level) throws InvalidCase {
        List<Placement> placements = new ArrayList<>();
        HolderGetter<Block> blocks = level.registryAccess().lookupOrThrow(Registries.BLOCK);
        for (Job.BlockSpec block : spec.blocks()) {
            if (outside(block.pos(), spec.size())) {
                throw new InvalidCase(null, block.pos(), "a position inside the stated size", block.state());
            }
            if (block.items() != null && block.nbt() != null) {
                throw new InvalidCase(null, block.pos(), "either \"items\" or \"nbt\"", block.state());
            }
            BlockState state = parseState(blocks, block.state(), null, block.pos());
            placements.add(new Placement(block.pos(), state, Contents.parse(block, state, level)));
        }
        placements.sort(Comparator.comparingInt(p -> p.pos().getY()));
        for (Map.Entry<String, BlockPos> port : spec.ports().entrySet()) {
            if (outside(port.getValue(), spec.size())) {
                throw new InvalidCase(null, port.getValue(), "a port inside the stated size", port.getKey());
            }
        }
        Map<Integer, BlockState> stepStates = new HashMap<>();
        for (Job.Step step : spec.steps()) {
            if (step.state() != null) {
                stepStates.put(step.index(), parseState(blocks, step.state(), step.index(), null));
            }
            if (step.item() != null) {
                Contents.stack(step.item(), 1, level, step.index(), null);
            }
            if (step.block() != null && !isBlock(step.block())) {
                throw new InvalidCase(step.index(), null, "a known block", step.block());
            }
        }
        return new Circuit(level, spec, placements, stepStates,
                spec.structure() == null ? null : readTemplate(spec, blocks, level));
    }

    /** Reads the file exactly as the game does for its own, upgrade included. */
    private static StructureTemplate readTemplate(Job.Case spec, HolderGetter<Block> blocks, ServerLevel level)
            throws InvalidCase {
        Path file = spec.structure();
        StructureTemplate template;
        try {
            CompoundTag tag = NbtIo.readCompressed(file, NbtAccounter.unlimitedHeap());
            template = StructureTemplate.load(blocks, DataFixTypes.STRUCTURE.updateToCurrentVersion(
                    level.getServer().getFixerUpper(), tag, NbtUtils.getDataVersion(tag, 500)));
        } catch (IOException | RuntimeException e) {
            throw new InvalidCase(null, null, "a structure the game can read", e.toString());
        }
        if (outside(farCorner(template.getSize()), spec.size())) {
            throw new InvalidCase(null, null, "a structure inside the stated size, " + spec.size().toShortString(),
                    template.getSize().toShortString());
        }
        return template;
    }

    private static boolean isBlock(String name) {
        Identifier id = Identifier.tryParse(name);
        return id != null && BuiltInRegistries.BLOCK.containsKey(id);
    }

    /** Position in the world of a position of the circuit as it is written. */
    BlockPos toWorld(BlockPos origin, BlockPos declared) {
        return origin.offset(shift).offset(declared.rotate(rotation));
    }

    BlockPos toDeclared(BlockPos origin, BlockPos world) {
        return world.subtract(origin).subtract(shift).rotate(inverse);
    }

    /** State to place for a state as it is written. */
    BlockState placed(BlockState declared) {
        return declared.rotate(rotation);
    }

    /** State of the world, brought back to the orientation of the circuit as it is written. */
    BlockState declared(BlockState world) {
        return world.rotate(inverse);
    }

    BlockPos port(Job.Step step) {
        return ports.get(step.port());
    }

    BlockState state(Job.Step step) {
        return stepStates.get(step.index());
    }

    /** Footprint once turned. */
    Vec3i placedSize() {
        boolean turned = rotation == Rotation.CLOCKWISE_90 || rotation == Rotation.COUNTERCLOCKWISE_90;
        return turned ? new Vec3i(size.getZ(), size.getY(), size.getX()) : size;
    }

    /** {@code step} and {@code pos} only serve to locate an error. */
    private static BlockState parseState(HolderGetter<Block> blocks, String text, Integer step, BlockPos pos)
            throws InvalidCase {
        try {
            StringReader reader = new StringReader(text);
            BlockState state = BlockStateParser.parseForBlock(blocks, reader, false).blockState();
            if (reader.canRead()) {
                throw new InvalidCase(step, pos, "a block state", text);
            }
            return state;
        } catch (CommandSyntaxException e) {
            throw new InvalidCase(step, pos, "a known block state", text + ": " + e.getMessage());
        }
    }

    private static boolean outside(BlockPos pos, Vec3i size) {
        return pos.getX() < 0 || pos.getY() < 0 || pos.getZ() < 0 || pos.getX() >= size.getX()
                || pos.getY() >= size.getY() || pos.getZ() >= size.getZ();
    }

    private static BlockPos farCorner(Vec3i size) {
        return new BlockPos(size.getX() - 1, size.getY() - 1, size.getZ() - 1);
    }

    /** The circuit and its surroundings, widened by {@code margin} blocks. */
    BoundingBox box(BlockPos origin, int margin) {
        return BoundingBox.fromCorners(origin, origin.offset(placedSize()).offset(-1, -1, -1)).inflatedBy(margin);
    }

    BoundingBox surroundings(BlockPos origin) {
        return box(origin, MARGIN);
    }

    /** Asks for the chunks without waiting, so that the game loads several at once. {@link #ready} says when. */
    void forceChunks(BlockPos origin) {
        chunks(origin).forEach(chunk -> level.getChunkSource().updateChunkForced(chunk, true));
    }

    /** A judged circuit no longer has to take memory or cost time. It stays readable until the end of the tick. */
    void releaseChunks(BlockPos origin) {
        chunks(origin).forEach(chunk -> level.getChunkSource().updateChunkForced(chunk, false));
    }

    /**
     * The game only runs scheduled ticks if the chunk, its neighbours and its entities are loaded, which happens in
     * the background: without this wait, a lamp or a repeater would stay frozen.
     */
    boolean ready(BlockPos origin) {
        // Not at every tick: with hundreds of circuits, asking would take more time than loading.
        return level.getGameTime() % 7 == 0
                && chunks(origin).stream().allMatch(chunk -> level.areEntitiesActuallyLoadedAndTicking(chunk)
                && level.getChunkSource().isPositionTicking(chunk.pack()));
    }

    private List<ChunkPos> chunks(BlockPos origin) {
        return box(origin, 2).intersectingChunks().toList();
    }

    /**
     * Places without any update or reaction: a wire would work out its shape and strength again while its neighbours
     * are not there yet, and would keep a wrong shape.
     */
    void place(BlockPos origin) {
        if (template != null) {
            template.placeInWorld(level, origin, origin, new StructurePlaceSettings().setKnownShape(true),
                    level.getRandom(), STRICT);
            return;
        }
        for (Placement placement : placements) {
            level.setBlock(toWorld(origin, placement.pos()), placed(placement.state()), STRICT);
        }
        for (Placement placement : placements) {
            BlockEntity entity = level.getBlockEntity(toWorld(origin, placement.pos()));
            if (placement.contents() != null && entity != null) {
                placement.contents().apply(entity, level);
            }
        }
    }

    /**
     * First difference between the declared circuit and what the game just placed from a file, contents and empty
     * cells included, or null. To be called in the tick of the placing. Without a file, there is nothing to compare.
     */
    Difference firstMisplaced(BlockPos origin) {
        if (template == null) {
            return null;
        }
        Difference declared = firstDeclaredDifference(origin);
        if (declared != null) {
            return declared;
        }
        for (Placement placement : placements) {
            if (placement.contents() != null) {
                CompoundTag expected = placement.contents().tag();
                CompoundTag actual = level.getBlockEntity(toWorld(origin, placement.pos()))
                        .saveCustomOnly(level.registryAccess());
                if (!expected.equals(actual)) {
                    return new Difference(placement.pos(), expected.toString(), actual.toString());
                }
            }
        }
        for (BlockPos pos : BlockPos.betweenClosed(BlockPos.ZERO, farCorner(size))) {
            BlockState state = level.getBlockState(toWorld(origin, pos));
            if (!state.isAir() && !declaredPositions.contains(pos)) {
                return new Difference(pos.immutable(), "minecraft:air", BlockStateParser.serialize(state));
            }
        }
        return null;
    }

    /**
     * Joins wires, walls and the other shapes to their neighbours, without telling anyone. Observers are left out:
     * for them, working out their shape again means seeing a change.
     */
    void connect(BlockPos origin) {
        // A wall depends on the one above: several passes, at most one per layer.
        boolean changed = true;
        for (int pass = 0; changed && pass <= size.getY(); pass++) {
            changed = false;
            for (Placement placement : placements) {
                BlockPos pos = toWorld(origin, placement.pos());
                BlockState state = level.getBlockState(pos);
                if (!(state.getBlock() instanceof ObserverBlock)) {
                    BlockState connected = Block.updateFromNeighbourShapes(state, level, pos);
                    changed |= connected != state && level.setBlock(pos, connected, STRICT);
                }
            }
        }
    }

    /** Placing does not check supports: yet the game would refuse a lever with nothing behind it. */
    Difference firstUnsupported(BlockPos origin) {
        for (Placement placement : placements) {
            if (!placed(placement.state()).canSurvive(level, toWorld(origin, placement.pos()))) {
                return new Difference(placement.pos(), "a support for this block",
                        BlockStateParser.serialize(placement.state()) + " without support");
            }
        }
        return null;
    }

    /**
     * Once everything is in place, each block reacts to its own placing (unsupported sand falls, an observer left on
     * turns off), then learns that its neighbours changed. Observers do not feel it. A rail does not have to react to
     * its placing: it would choose its direction, already written. A detector rail must still check that a minecart
     * keeps it on.
     */
    void wake(BlockPos origin) {
        for (Placement placement : placements) {
            BlockPos pos = toWorld(origin, placement.pos());
            BlockState state = level.getBlockState(pos);
            if (state.getBlock() instanceof DetectorRailBlock) {
                state.tick(level, pos, level.getRandom());
            } else if (!(state.getBlock() instanceof BaseRailBlock)) {
                state.onPlace(level, pos, Blocks.AIR.defaultBlockState(), false);
            }
        }
        for (Placement placement : placements) {
            level.neighborChanged(toWorld(origin, placement.pos()), placement.state().getBlock(), null);
        }
    }

    /** Replays for each block the shape updates of the six sides, which set off observers. */
    void shake(BlockPos origin) {
        for (Placement placement : placements) {
            BlockPos pos = toWorld(origin, placement.pos());
            BlockState state = level.getBlockState(pos);
            Block.updateOrDestroy(state, Block.updateFromNeighbourShapes(state, level, pos), level, pos,
                    Block.UPDATE_ALL);
        }
    }

    /**
     * First difference from the declared state, or null. The declared blocks are not enough: a block left in an empty
     * cell, in the circuit or around it, is a difference too. For a declared block, only the declared state counts.
     */
    Difference firstDifference(BlockPos origin, Activity activity) {
        Difference declared = firstDeclaredDifference(origin);
        BlockPos left = declared == null ? activity.firstNotRestored(
                pos -> !declaredPositions.contains(toDeclared(origin, pos))) : null;
        return left == null ? declared : new Difference(toDeclared(origin, left),
                BlockStateParser.serialize(declared(activity.before(left))),
                BlockStateParser.serialize(declared(level.getBlockState(left))));
    }

    private Difference firstDeclaredDifference(BlockPos origin) {
        for (Placement placement : placements) {
            BlockState actual = declared(level.getBlockState(toWorld(origin, placement.pos())));
            if (actual != placement.state()) {
                return new Difference(placement.pos(), BlockStateParser.serialize(placement.state()),
                        BlockStateParser.serialize(actual));
            }
            Difference moved = placement.contents() == null ? null : firstMovedItem(origin, placement);
            if (moved != null) {
                return moved;
            }
        }
        return null;
    }

    private Difference firstMovedItem(BlockPos origin, Placement placement) {
        List<ItemStack> expected = placement.contents().items();
        List<ItemStack> actual = Contents.items(level.getBlockEntity(toWorld(origin, placement.pos())));
        for (int slot = 0; slot < expected.size(); slot++) {
            if (!ItemStack.matches(expected.get(slot), actual.get(slot))) {
                return new Difference(placement.pos(),
                        "slot " + slot + ": " + Contents.describe(expected.get(slot)),
                        "slot " + slot + ": " + Contents.describe(actual.get(slot)));
            }
        }
        return null;
    }

    /** Block that arrived outside the stated size, for example pushed by a piston, or null. */
    Difference firstOutside(BlockPos origin) {
        BoundingBox inside = box(origin, 0);
        BoundingBox around = surroundings(origin);
        for (BlockPos pos : BlockPos.betweenClosed(around.minX(), Math.max(around.minY(), origin.getY()), around.minZ(),
                around.maxX(), around.maxY(), around.maxZ())) {
            BlockState state = level.getBlockState(pos);
            if (!inside.isInside(pos) && !state.isAir()) {
                return new Difference(toDeclared(origin, pos), "nothing outside the stated size",
                        BlockStateParser.serialize(state));
            }
        }
        return null;
    }

    /** The circuit as it is in the world, in the format of the job files (without the ports). */
    JsonObject capture(BlockPos origin) {
        JsonArray blocks = new JsonArray();
        for (int y = 0; y < size.getY(); y++) {
            for (int z = 0; z < size.getZ(); z++) {
                for (int x = 0; x < size.getX(); x++) {
                    BlockPos pos = new BlockPos(x, y, z);
                    BlockState state = declared(level.getBlockState(toWorld(origin, pos)));
                    if (state.isAir()) {
                        continue;
                    }
                    JsonObject block = new JsonObject();
                    block.add("pos", ResultWriter.position(pos));
                    block.addProperty("state", BlockStateParser.serialize(state));
                    BlockEntity entity = level.getBlockEntity(toWorld(origin, pos));
                    CompoundTag tag = entity == null ? new CompoundTag() : entity.saveCustomOnly(level.registryAccess());
                    if (!tag.isEmpty()) {
                        block.addProperty("nbt", tag.toString());
                    }
                    blocks.add(block);
                }
            }
        }
        JsonObject json = new JsonObject();
        json.add("size", ResultWriter.position(size));
        json.add("blocks", blocks);
        return json;
    }
}
