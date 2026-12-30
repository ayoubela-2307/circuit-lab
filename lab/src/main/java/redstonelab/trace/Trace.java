package redstonelab.trace;

import com.google.gson.Gson;
import com.google.gson.GsonBuilder;
import com.google.gson.JsonArray;
import com.google.gson.JsonNull;
import com.google.gson.JsonObject;
import net.minecraft.commands.arguments.blocks.BlockStateParser;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.levelgen.structure.BoundingBox;
import net.minecraft.world.ticks.ScheduledTick;

import java.io.BufferedWriter;
import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.Set;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.function.Consumer;
import java.util.function.UnaryOperator;

/** Record of the events of an area, one JSON line per event. It observes, it changes nothing. */
public final class Trace implements AutoCloseable {
    private static final List<Trace> ACTIVE = new CopyOnWriteArrayList<>();
    /** Beyond, a forgotten clock would fill the disk. */
    private static final int MAX_EVENTS = 200_000;
    /** What a replay needs: the states, and which piston moves what. */
    private static final Set<String> CHANGES = Set.of("block", "block_event");
    private static final Gson GSON = new GsonBuilder().serializeNulls().create();

    private final Level level;
    private final BoundingBox box;
    private final UnaryOperator<BlockPos> toDeclared;
    private final long start;
    private final BufferedWriter writer;
    private final boolean onlyChanges;
    private long lastTick = Long.MIN_VALUE;
    private int order;
    private int events;

    private Trace(Level level, BoundingBox box, UnaryOperator<BlockPos> toDeclared, long start,
                  Path file, boolean onlyChanges) throws IOException {
        this.level = level;
        this.box = box;
        this.toDeclared = toDeclared;
        this.start = start;
        this.writer = Files.newBufferedWriter(file);
        this.onlyChanges = onlyChanges;
    }

    /**
     * Follows {@code box}; ticks are counted from {@code start}, positions converted by {@code toDeclared}.
     * With {@code onlyChanges}, only the changes of state and the block events, those of pistons included.
     */
    public static Trace watch(Level level, BoundingBox box, UnaryOperator<BlockPos> toDeclared, long start,
                              Path file, boolean onlyChanges) {
        try {
            Trace trace = new Trace(level, box, toDeclared, start, file, onlyChanges);
            ACTIVE.add(trace);
            return trace;
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }

    public static boolean active() {
        return !ACTIVE.isEmpty();
    }

    /** {@code details} is only called if the position is followed. */
    public static void record(Object level, BlockPos pos, String type, Consumer<JsonObject> details) {
        for (Trace trace : ACTIVE) {
            if (trace.level == level && trace.box.isInside(pos)) {
                trace.write(pos, type, details);
            }
        }
    }

    /** {@code ticks} does not know its world: the followed area is found through its tick queue. */
    public static void recordScheduled(Object ticks, ScheduledTick<?> tick, Block block) {
        for (Trace trace : ACTIVE) {
            if (trace.level.getBlockTicks() == ticks && trace.box.isInside(tick.pos())) {
                trace.write(tick.pos(), "scheduled", json -> {
                    json.addProperty("block", describe(block));
                    json.addProperty("delay", tick.triggerTick() - trace.level.getGameTime());
                    json.addProperty("priority", tick.priority().getValue());
                });
            }
        }
    }

    public static String describe(BlockState state) {
        return BlockStateParser.serialize(state);
    }

    public static String describe(Block block) {
        return BuiltInRegistries.BLOCK.getKey(block).toString();
    }

    private void write(BlockPos pos, String type, Consumer<JsonObject> details) {
        if (onlyChanges && !CHANGES.contains(type)) {
            return;
        }
        long tick = level.getGameTime() - start;
        if (events >= MAX_EVENTS) {
            if (events == MAX_EVENTS) {
                events++;
                JsonObject last = new JsonObject();
                last.addProperty("t", tick);
                last.addProperty("n", order);
                last.addProperty("type", "truncated");
                last.add("pos", JsonNull.INSTANCE);
                append(last);
            }
            return;
        }
        events++;
        if (tick != lastTick) {
            lastTick = tick;
            order = 0;
            flush();
        }
        JsonObject json = new JsonObject();
        json.addProperty("t", tick);
        json.addProperty("n", order++);
        json.addProperty("type", type);
        JsonArray relative = new JsonArray();
        BlockPos declared = toDeclared.apply(pos);
        relative.add(declared.getX());
        relative.add(declared.getY());
        relative.add(declared.getZ());
        json.add("pos", relative);
        details.accept(json);
        append(json);
    }

    private void append(JsonObject json) {
        try {
            writer.write(GSON.toJson(json));
            writer.write('\n');
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }

    /** A forced stop does not flush the buffers: at least every finished tick is kept. */
    private void flush() {
        try {
            writer.flush();
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }

    @Override
    public void close() {
        ACTIVE.remove(this);
        try {
            writer.close();
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }
}
