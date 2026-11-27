# Patches meta/il2cpp.py (Il2CppInspectorRedux generated Ghidra script) at run time:
# 1. import sys (generator only imports it under TYPE_CHECKING)
# 2. Ghidra 12.2 removed the ApplyFunctionSignatureCmd(Address, FunctionSignature,
#    SourceType, boolean, boolean) overload; use FunctionRenameOption.NO_CHANGE
# 3. guard define_data_array and set_function_type so one bad metadata entry
#    cannot abort the whole pass; failures are logged and counted
import sys

p = "meta/il2cpp.py"
s = open(p).read()

if "\nimport sys\n" not in s:
    lines = s.splitlines(keepends=True)
    lines.insert(8, "import sys\n")
    s = "".join(lines)

s = s.replace(
    "from ghidra.app.cmd.function import ApplyFunctionSignatureCmd\n",
    "from ghidra.app.cmd.function import ApplyFunctionSignatureCmd, FunctionRenameOption\n",
    1,
)

old_ft = """        typeSig = CParserUtils.parseSignature(
            DataTypeManagerService @ None,  # type: ignore
            currentProgram,
            type,
        )
        ApplyFunctionSignatureCmd(
            self._to_address(address), typeSig, SourceType.USER_DEFINED, False, True
        ).applyTo(currentProgram, monitor)
"""
new_ft = """        try:
            typeSig = CParserUtils.parseSignature(
                DataTypeManagerService @ None,  # type: ignore
                currentProgram,
                type,
            )
            ApplyFunctionSignatureCmd(
                self._to_address(address), typeSig, SourceType.USER_DEFINED, False, FunctionRenameOption.NO_CHANGE
            ).applyTo(currentProgram, monitor)
        except Exception as e:
            print("Failed to set function type: %s: %s" % (type, e))
"""
if "FunctionRenameOption.NO_CHANGE" not in s:
    assert old_ft in s, "set_function_type block not found"
    s = s.replace(old_ft, new_ft, 1)

old_da = """        t = getDataTypes(type)[0]
        a = ArrayDataType(t, count, t.getLength())
        addr = self._to_address(address)
        removeDataAt(addr)
        createData(addr, a)
"""
new_da = """        try:
            t = getDataTypes(type)[0]
            a = ArrayDataType(t, count, t.getLength())
            addr = self._to_address(address)
            removeDataAt(addr)
            createData(addr, a)
        except Exception as e:
            print("Failed to define array: %s x %s: %s" % (type, count, e))
"""
if "Failed to define array" not in s:
    assert old_da in s, "define_data_array block not found"
    s = s.replace(old_da, new_da, 1)

open(p, "w").write(s)
print("il2cpp.py patched ok")
