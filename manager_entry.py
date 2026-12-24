import os
import sys
if getattr(sys,"frozen",False):
    for key in ("TCL_LIBRARY","TK_LIBRARY"):
        if key in os.environ:
            try:
                os.environ[key]=os.path.relpath(os.environ[key])
            except ValueError:
                pass
sys.argv.append("--manage-test")
import runpy
runpy.run_module("app",run_name="__main__")
