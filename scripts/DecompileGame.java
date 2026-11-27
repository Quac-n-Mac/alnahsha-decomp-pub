// Ghidra headless postScript: decompile every function whose name starts with a game class (scripts/game_classes.txt)
import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.*;
import ghidra.program.model.listing.*;
import ghidra.program.model.symbol.*;
import java.io.*;
import java.nio.file.*;
import java.util.*;

public class DecompileGame extends GhidraScript {
  @Override public void run() throws Exception {
    String[] a = getScriptArgs();
    Set<String> cls = new HashSet<>(Files.readAllLines(Paths.get(a[0])));
    File out = new File(a[1]); out.mkdirs();
    DecompInterface di = new DecompInterface(); di.openProgram(currentProgram);
    Map<String,PrintWriter> w = new HashMap<>();
    int n = 0, failed = 0;
    for (Function f : currentProgram.getFunctionManager().getFunctions(true)) {
      try {
        String name = f.getName(true);
        String simple = null;
        for (Namespace ns = f.getParentNamespace(); ns != null && !ns.isGlobal(); ns = ns.getParentNamespace()) {
          String nname = ns.getName();
          int plus = nname.indexOf('+');
          String outer = plus >= 0 ? nname.substring(0, plus) : nname;
          if (cls.contains(nname)) { simple = nname; break; }
          if (cls.contains(outer)) { simple = outer; break; }
        }
        if (simple == null) continue;
        DecompileResults r = di.decompileFunction(f, 60, monitor);
        if (!r.decompileCompleted()) { failed++; continue; }
        PrintWriter pw = w.computeIfAbsent(simple, k -> { try { return new PrintWriter(new File(out, k + ".c")); } catch (Exception e) { throw new RuntimeException(e);} });
        pw.println("// " + name + " @ " + f.getEntryPoint());
        pw.println(r.getDecompiledFunction().getC());
        pw.flush();
        n++;
      } catch (Exception e) { failed++; }
    }
    for (PrintWriter p : w.values()) p.close();
    println("decompiled " + n + " functions in " + w.size() + " classes (" + failed + " failed)");
  }
}
