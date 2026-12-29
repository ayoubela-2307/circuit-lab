package redstonelab.trace;

import net.minecraft.core.BlockPos;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.levelgen.structure.BoundingBox;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.function.Predicate;

/** Remembers what changed in an area: to know whether it calmed down, and whether it came back to its start. */
public final class Activity implements AutoCloseable {
    private static final List<Activity> ACTIVE = new CopyOnWriteArrayList<>();

    private final Level level;
    private final BoundingBox box;
    /** Starting state of each cell that changed at least once, empty cells included. */
    private final Map<BlockPos, BlockState> before = new LinkedHashMap<>();
    private long lastTime;
    private BlockPos lastPos;

    private Activity(Level level, BoundingBox box) {
        this.level = level;
        this.box = box;
        this.lastTime = level.getGameTime();
    }

    /** True if no circuit is placed. */
    public static boolean none() {
        return ACTIVE.isEmpty();
    }

    public static Activity watch(Level level, BoundingBox box) {
        Activity activity = new Activity(level, box);
        ACTIVE.add(activity);
        return activity;
    }

    /** A block changed state ({@code old} is the former one), or a container changed contents ({@code old} is null). */
    public static void changed(Level level, BlockPos pos, BlockState old) {
        for (Activity activity : ACTIVE) {
            if (activity.level == level && activity.box.isInside(pos)) {
                activity.lastTime = level.getGameTime();
                activity.lastPos = pos.immutable();
                if (old != null) {
                    activity.before.putIfAbsent(activity.lastPos, old);
                }
            }
        }
    }

    /** First cell kept by {@code filter} that did not come back to its starting state, or null. */
    public BlockPos firstNotRestored(Predicate<BlockPos> filter) {
        for (Map.Entry<BlockPos, BlockState> entry : before.entrySet()) {
            if (level.getBlockState(entry.getKey()) != entry.getValue() && filter.test(entry.getKey())) {
                return entry.getKey();
            }
        }
        return null;
    }

    public BlockState before(BlockPos pos) {
        return before.get(pos);
    }

    public long quietTicks() {
        return level.getGameTime() - lastTime;
    }

    /** Absolute position of the last change, or null if there was none. */
    public BlockPos lastPos() {
        return lastPos;
    }

    public BlockState lastState() {
        return level.getBlockState(lastPos);
    }

    @Override
    public void close() {
        ACTIVE.remove(this);
    }
}
