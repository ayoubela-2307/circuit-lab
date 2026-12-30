package redstonelab;

import net.minecraft.core.BlockPos;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.clock.ClockTimeMarkers;
import net.minecraft.world.level.gamerules.GameRules;
import redstonelab.trace.Activity;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.file.Path;
import java.util.List;
import java.util.Map;
import java.util.concurrent.locks.LockSupport;

/** Spreads the cases over the world and moves them forward together, as many at once as memory allows. */
public final class LabEngine {
    /** Gap between two circuits: they share no chunk, and a sculk sensor hears no further than 16 blocks. */
    private static final int SPACING = 32;
    /**
     * Length of a row of circuits. Each one also keeps loaded the chunks up to about ten around it: in a single
     * line, these borders would fill the memory.
     */
    private static final int ROW = 1024;
    /** Chunks loaded at once, borders included. With 1 GB of memory, three times more would almost freeze the game. */
    private static final int MAX_CHUNKS = 3000;

    /** A case and its shaken copy; {@code shake} is null if the circuit has no resting state. */
    private record Entry(Run run, ShakeRun shake) {
    }

    private final Job job;
    private final ServerLevel level;
    /** Null before the case starts, and once it is judged. */
    private final Entry[] entries;
    private final CaseRun.Result[] results;
    private int started;
    private int loadedChunks;
    private final int firstX;
    private BlockPos next;
    /** The largest circuit of the current row. */
    private int depth;

    public LabEngine(Job job, ServerLevel level, BlockPos origin) {
        this.job = job;
        this.level = level;
        // Nothing must grow, spawn or change on its own during a test: it is always noon, with fair weather.
        MinecraftServer server = level.getServer();
        GameRules rules = level.getGameRules();
        rules.set(GameRules.RANDOM_TICK_SPEED, 0, server);
        rules.set(GameRules.SPAWN_MOBS, false, server);
        rules.set(GameRules.ADVANCE_TIME, false, server);
        rules.set(GameRules.ADVANCE_WEATHER, false, server);
        level.dimensionType().defaultClock().ifPresent(
                clock -> server.clockManager().moveToTimeMarker(clock, ClockTimeMarkers.NOON));
        this.next = origin.offset(SPACING, 2, 0);
        this.firstX = next.getX();
        this.entries = new Entry[job.cases().size()];
        this.results = new CaseRun.Result[job.cases().size()];
    }

    private void start(int i) {
        Job.Case spec = job.cases().get(i);
        if (spec.kind() == Job.Kind.REGISTRY) {
            results[i] = export(spec.id());
            return;
        }
        try {
            entries[i] = prepare(spec);
            loadedChunks += chunks(spec);
        } catch (InvalidCase e) {
            results[i] = new CaseRun.Result(spec.id(), false, 0, null, Map.of(),
                    new CaseRun.Failure("invalid", 0, e.step, e.pos, e.expected, e.actual));
        }
    }

    /** What a case keeps loaded: its chunks and their borders, a second time for the shaken copy. */
    private static int chunks(Job.Case spec) {
        int side = Math.max(spec.size().getX(), spec.size().getZ()) / 16 + 5;
        return side * side * (spec.kind() == Job.Kind.SCENARIO && spec.rest() ? 2 : 1);
    }

    private CaseRun.Result export(String id) {
        try {
            Registry.write(job.outDir().resolve(id + ".registry.json"));
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
        return new CaseRun.Result(id, true, 0, null, Map.of(), null);
    }

    private Entry prepare(Job.Case spec) throws InvalidCase {
        if (spec.problem() != null) {
            throw new InvalidCase(spec.problem().step(), null, "a readable case", spec.problem().message());
        }
        Circuit circuit = Circuit.parse(spec, level);
        if (spec.kind() == Job.Kind.SETTLE) {
            Path file = job.outDir().resolve(spec.id() + ".settled.json");
            return new Entry(new SettleRun(spec.id(), circuit, level, allot(spec), file), null);
        }
        Path traceFile = job.trace() || spec.record() ? job.outDir().resolve(spec.id() + ".trace.jsonl") : null;
        CaseRun run = new CaseRun(spec, circuit, level, allot(spec), traceFile, !job.trace());
        return new Entry(run, spec.rest() ? new ShakeRun(circuit, level, allot(spec), null) : null);
    }

    private BlockPos allot(Job.Case spec) {
        int size = Math.max(spec.size().getX(), spec.size().getZ());
        if (next.getX() > firstX + ROW) {
            next = new BlockPos(firstX, next.getY(), next.getZ() + depth + SPACING);
            depth = 0;
        }
        // The first free place that falls on the right spot in a chunk.
        BlockPos origin = new BlockPos(next.getX() + Math.floorMod(spec.location().chunkX() - next.getX(), 16),
                next.getY(), next.getZ() + Math.floorMod(spec.location().chunkZ() - next.getZ(), 16));
        next = new BlockPos(origin.getX() + size + SPACING, next.getY(), next.getZ());
        // The place in the chunk can shift a circuit by 15 blocks towards the back.
        depth = Math.max(depth, size + 15);
        return origin;
    }

    /** Moves every case forward by one tick. True when all are done. */
    public boolean tick() {
        while (started < results.length
                && (loadedChunks == 0 || loadedChunks + chunks(job.cases().get(started)) <= MAX_CHUNKS)) {
            start(started++);
        }
        boolean done = started == results.length;
        for (int i = 0; i < started; i++) {
            if (results[i] == null) {
                results[i] = advance(entries[i]);
                if (results[i] == null) {
                    done = false;
                } else {
                    entries[i] = null;
                    loadedChunks -= chunks(job.cases().get(i));
                }
            }
        }
        if (!done && Activity.none()) {
            // Nothing to simulate while the chunks load: leave the processor to that loading.
            LockSupport.parkNanos(1_000_000);
        }
        return done;
    }

    /** Null as long as the case is not judged. A failure of the scenario comes before that of the shake. */
    private static CaseRun.Result advance(Entry entry) {
        boolean ran = entry.run().tick();
        boolean shaken = entry.shake() == null || entry.shake().tick();
        if (!ran) {
            return null;
        }
        CaseRun.Result result = entry.run().result();
        if (!result.ok() && !shaken) {
            entry.shake().finish();
        }
        if (!result.ok() || (shaken && (entry.shake() == null || entry.shake().failure() == null))) {
            return result;
        }
        return shaken ? new CaseRun.Result(result.id(), false, result.ticks(), result.origin(), result.seen(),
                entry.shake().failure()) : null;
    }

    public List<CaseRun.Result> results() {
        return List.of(results);
    }
}
