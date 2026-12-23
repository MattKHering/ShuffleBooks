"""PyInstaller runtime hook for bundled audio tools."""
import os
import sys
if getattr(sys,"frozen",False):
    os.environ["PATH"]=sys._MEIPASS+os.pathsep+os.environ.get("PATH","")
