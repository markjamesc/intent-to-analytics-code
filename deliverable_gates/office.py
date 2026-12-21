"""Isolated LibreOffice conversion for formula checks and optional previews."""
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def convert(office, source, dest):
    with TemporaryDirectory() as tmp:
        folder = Path(tmp).resolve()
        env = dict(os.environ, HOME=str(folder), TMPDIR=str(folder), SAL_USE_VCLPLUGIN="svp")
        cmd = [office, "-env:UserInstallation=" + (folder / "profile").as_uri(), "--headless",
               "--convert-to", dest.suffix[1:], "--outdir", str(dest.parent), str(source)]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=90, env=env)
        if result.returncode == 0 and dest.is_file():
            return "soffice"
        # Some restricted runners cannot bind the local socket used by soffice.
        # Use the same engine through the stable LibreOfficeKit C interface.
        program = Path(office).resolve().parent
        if not (program / "libmergedlo.so").exists():
            raise RuntimeError("conversion failed " + result.stderr + result.stdout)
        subprocess.run([sys.executable, __file__, program, folder, source, dest],
                       check=True, timeout=90, env=env, capture_output=True)
        if not dest.is_file():
            raise RuntimeError("LibreOfficeKit produced no output")
        return "LibreOfficeKit"


def kit_export(program, folder, source, dest):
    import ctypes as ct
    ptr, string = ct.c_void_p, ct.c_char_p

    def method(obj, slot, result, *args):
        # Both public class tables begin with nSize, destroy, then load/saveAs.
        table = ct.cast(obj, ct.POINTER(ct.POINTER(ptr)))[0]
        return ct.CFUNCTYPE(result, ptr, *args)(table[slot])

    lib = ct.CDLL(str(program / "libmergedlo.so"), mode=ct.RTLD_GLOBAL)
    init = lib.libreofficekit_hook_2
    init.restype, init.argtypes = ptr, [string, string]
    office = init(bytes(program), (folder / "kit").as_uri().encode())
    if not office:
        return 1
    doc = method(office, 2, ptr, string)(office, source.as_uri().encode())
    if not doc:
        return 1
    save = method(doc, 2, ct.c_int, string, string, string)
    ok = save(doc, dest.as_uri().encode(), dest.suffix[1:].encode(), None)
    method(doc, 1, None)(doc)
    method(office, 1, None)(office)
    return int(not ok)


if __name__ == "__main__":
    sys.exit(kit_export(*map(Path, sys.argv[1:])))
