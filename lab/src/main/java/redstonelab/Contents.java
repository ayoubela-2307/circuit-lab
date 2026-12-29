package redstonelab;

import com.mojang.brigadier.StringReader;
import com.mojang.brigadier.exceptions.CommandSyntaxException;
import net.minecraft.commands.arguments.item.ItemParser;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.nbt.ListTag;
import net.minecraft.nbt.Tag;
import net.minecraft.nbt.TagParser;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.util.ProblemReporter;
import net.minecraft.world.Container;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.block.EntityBlock;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.storage.TagValueInput;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/** What a block holds besides its state: items, strength of a comparator, and so on. */
record Contents(CompoundTag tag, List<ItemStack> items) {
    /** Items already read: a “by” step asks for the same one at every tick, sometimes a box of 27 stacks. */
    private static final Map<String, ItemStack> READ = new HashMap<>();

    /** Null if this block holds nothing of the kind. */
    static Contents parse(Job.BlockSpec spec, BlockState state, ServerLevel level) throws InvalidCase {
        BlockEntity entity = state.getBlock() instanceof EntityBlock block
                ? block.newBlockEntity(spec.pos(), state) : null;
        if (entity == null) {
            if (spec.nbt() != null || spec.items() != null) {
                throw new InvalidCase(null, spec.pos(), "a block that has contents", spec.state());
            }
            return null;
        }
        if (spec.nbt() != null) {
            load(entity, spec, level);
        }
        if (spec.items() != null) {
            fill(entity, spec, level);
        }
        return new Contents(entity.saveCustomOnly(level.registryAccess()), items(entity));
    }

    private static void load(BlockEntity entity, Job.BlockSpec spec, ServerLevel level) throws InvalidCase {
        ProblemReporter.Collector problems = new ProblemReporter.Collector();
        CompoundTag tag;
        try {
            tag = TagParser.parseCompoundFully(spec.nbt());
            entity.loadCustomOnly(TagValueInput.create(problems, level.registryAccess(), tag));
        } catch (CommandSyntaxException e) {
            throw new InvalidCase(null, spec.pos(), "readable data", e.getMessage());
        }
        if (problems.hasAnyProblems()) {
            throw new InvalidCase(null, spec.pos(), "data the game knows", problems.getReport());
        }
        String lost = firstLost(tag, entity.saveCustomOnly(level.registryAccess()));
        if (lost != null) {
            throw new InvalidCase(null, spec.pos(), "data this block keeps", lost + " was ignored by the game");
        }
    }

    /** The game ignores a misspelt key or an out-of-range slot without a word. */
    private static String firstLost(CompoundTag given, CompoundTag kept) {
        for (String key : given.keySet()) {
            Tag before = given.get(key);
            Tag after = kept.get(key);
            if (after == null || before instanceof ListTag list && (!(after instanceof ListTag same)
                    || same.size() != list.size())) {
                return key;
            }
        }
        return null;
    }

    private static void fill(BlockEntity entity, Job.BlockSpec spec, ServerLevel level) throws InvalidCase {
        if (!(entity instanceof Container container)) {
            throw new InvalidCase(null, spec.pos(), "a container", spec.state());
        }
        for (Job.ItemSpec item : spec.items()) {
            ItemStack stack = stack(item.item(), item.count(), level, null, spec.pos());
            if (item.slot() < 0 || item.slot() >= container.getContainerSize()
                    || !container.getItem(item.slot()).isEmpty()) {
                throw new InvalidCase(null, spec.pos(), "a free slot between 0 and "
                        + (container.getContainerSize() - 1), "slot " + item.slot());
            }
            if (item.count() > stack.getMaxStackSize()) {
                throw new InvalidCase(null, spec.pos(), "at most " + stack.getMaxStackSize() + " items per slot",
                        item.count() + " × " + item.item());
            }
            container.setItem(item.slot(), stack);
        }
    }

    /** {@code step} and {@code pos} only serve to locate an error. */
    static ItemStack stack(String item, int count, ServerLevel level, Integer step, BlockPos pos) throws InvalidCase {
        ItemStack known = READ.get(item);
        if (known == null) {
            known = read(item, step, pos, level);
            READ.put(item, known);
        }
        if (count < 1) {
            throw new InvalidCase(step, pos, "a positive number", count + " × " + item);
        }
        return known.copyWithCount(count);
    }

    private static ItemStack read(String item, Integer step, BlockPos pos, ServerLevel level) throws InvalidCase {
        try {
            StringReader reader = new StringReader(item);
            var input = new ItemParser(level.registryAccess()).parse(reader);
            if (reader.canRead()) {
                throw new InvalidCase(step, pos, "a known item", item);
            }
            return input.createItemStack(1);
        } catch (CommandSyntaxException e) {
            throw new InvalidCase(step, pos, "a known item", item + ": " + e.getMessage());
        }
    }

    /** Copy of the items of a container, slot by slot; empty list for the other blocks. */
    static List<ItemStack> items(BlockEntity entity) {
        List<ItemStack> items = new ArrayList<>();
        if (entity instanceof Container container) {
            for (int slot = 0; slot < container.getContainerSize(); slot++) {
                items.add(container.getItem(slot).copy());
            }
        }
        return items;
    }

    static String describe(ItemStack stack) {
        return stack.isEmpty() ? "empty" : stack.getCount() + " × " + BuiltInRegistries.ITEM.getKey(stack.getItem())
                + (stack.getComponentsPatch().isEmpty() ? "" : " " + stack.getComponentsPatch());
    }

    void apply(BlockEntity entity, ServerLevel level) {
        entity.loadCustomOnly(TagValueInput.create(ProblemReporter.DISCARDING, level.registryAccess(), tag.copy()));
    }
}
