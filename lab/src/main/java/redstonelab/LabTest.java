package redstonelab;

import net.fabricmc.fabric.api.event.lifecycle.v1.ServerTickEvents;
import net.fabricmc.fabric.api.gametest.v1.GameTest;
import net.minecraft.core.BlockPos;
import net.minecraft.gametest.framework.GameTestHelper;

import java.io.IOException;
import java.nio.file.Path;

/** The only GameTest of the project: it runs every case of the job file. */
public class LabTest {
    // No limit in ticks: a big healthy launch plays hundreds of thousands. Watchdog looks after the time.
    @GameTest(maxTicks = Integer.MAX_VALUE)
    public void run(GameTestHelper helper) {
        String jobPath = System.getProperty("redstone.job");
        if (jobPath == null) {
            helper.fail("no job file: launch with -Pjob=<path>");
            return;
        }
        Job job;
        try {
            job = Job.read(Path.of(jobPath));
        } catch (IOException | RuntimeException e) {
            throw abort(e);
        }
        Watchdog.start(job.timeoutSeconds(), "the tests");
        LabEngine engine = new LabEngine(job, helper.getLevel(), origin(helper));
        // Not helper.onEachTick: it books one appointment per possible tick in advance, and reads them all at every tick.
        ServerTickEvents.END_SERVER_TICK.register(server -> {
            try {
                if (engine.tick()) {
                    // A failing circuit is not a failing lab: result.json carries the verdict.
                    ResultWriter.write(job, engine.results());
                    // Immediate stop: saving a throwaway world would take tens of seconds.
                    Runtime.getRuntime().halt(0);
                }
            } catch (IOException | RuntimeException e) {
                throw abort(e);
            }
        });
    }

    /** The GameTest is placed at random; the lab always works in the same spot. */
    private static BlockPos origin(GameTestHelper helper) {
        return new BlockPos(0, helper.absolutePos(BlockPos.ZERO).getY(), 0);
    }

    /** Error of the lab itself: the game stops without a result, redkit reports it. */
    static IllegalStateException abort(Exception cause) {
        cause.printStackTrace();
        Runtime.getRuntime().halt(4);
        return new IllegalStateException(cause);
    }
}
