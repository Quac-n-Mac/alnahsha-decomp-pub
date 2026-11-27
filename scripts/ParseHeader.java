// Ghidra headless postScript: parse a C header (arg 0) into the current program's
// data type manager, so il2cpp.py finds the Il2Cpp types it checks for.
// _GHIDRA_ is required: the header strips its C++ namespace when it is defined.
import ghidra.app.script.GhidraScript;
import ghidra.app.util.cparser.C.CParserUtils;
import ghidra.program.model.data.DataTypeManager;

public class ParseHeader extends GhidraScript {
  @Override public void run() throws Exception {
    String header = getScriptArgs()[0];
    CParserUtils.parseHeaderFiles(
      new DataTypeManager[]{ currentProgram.getDataTypeManager() },
      new String[]{ header },
      new String[0],
      new String[]{ "-D_GHIDRA_" },
      currentProgram.getDataTypeManager(),
      monitor);
    println("parsed header into program: " + header);
  }
}
