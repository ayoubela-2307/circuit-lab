package redstonelab;

import net.fabricmc.api.ModInitializer;

import java.io.IOException;
import java.nio.file.Path;

/** Watches the start of the game, even before the GameTest begins. */
public class LabMod implements ModInitializer {
    @Override
    public void onInitialize() {
        String jobPath = System.getProperty("redstone.job");
        if (jobPath == null) {
            return;
        }
        try {
            Watchdog.start(Job.read(Path.of(jobPath)).startupSeconds(), "the start");
        } catch (IOException | RuntimeException e) {
            throw LabTest.abort(e);
        }
    }
}
