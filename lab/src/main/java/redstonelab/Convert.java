package redstonelab;

import net.minecraft.SharedConstants;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.nbt.NbtAccounter;
import net.minecraft.nbt.NbtIo;
import net.minecraft.nbt.NbtUtils;
import net.minecraft.server.Bootstrap;
import net.minecraft.util.datafix.DataFixTypes;
import net.minecraft.util.datafix.DataFixers;

import java.io.IOException;
import java.nio.file.DirectoryStream;
import java.nio.file.Files;
import java.nio.file.Path;

/** Upgrades structures from old versions with the game's own converter. No world, no server. */
public final class Convert {
    private Convert() {
    }

    /** {@code args}: the folder of the structures, then the one to write to. A failure is written to {@code <name>.error}. */
    public static void main(String[] args) throws IOException {
        SharedConstants.tryDetectVersion();
        Bootstrap.bootStrap();
        Path target = Path.of(args[1]);
        try (DirectoryStream<Path> files = Files.newDirectoryStream(Path.of(args[0]), "*.nbt")) {
            for (Path file : files) {
                String name = file.getFileName().toString();
                try {
                    NbtIo.writeCompressed(upgraded(NbtIo.readCompressed(file, NbtAccounter.unlimitedHeap())),
                            target.resolve(name));
                } catch (IOException | RuntimeException | StackOverflowError e) {
                    Files.writeString(target.resolve(name.replace(".nbt", ".error")), e.toString());
                }
            }
        }
    }

    private static CompoundTag upgraded(CompoundTag tag) {
        CompoundTag updated = DataFixTypes.STRUCTURE.updateToCurrentVersion(DataFixers.getDataFixer(), tag,
                NbtUtils.getDataVersion(tag));
        // Faced with a structure it does not understand, the converter only logs a message and returns it untouched.
        if (updated.getListOrEmpty("palette").getCompoundOrEmpty(0).getString("id").isEmpty()) {
            throw new IllegalStateException("structure returned without conversion");
        }
        return NbtUtils.addCurrentDataVersion(updated);
    }
}
