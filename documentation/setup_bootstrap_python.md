# Setting up bootstrap Python

Bootstrap Python is the installed CPython interpreter that runs build helpers and creates the documentation venv. The target is the CPython release being built. PSUB reads the target from `Include\patchlevel.h` in a source directory or in the verified archive.

## Bootstrap and target policy

| Bootstrap executable | Allowed target and mode |
|---|---|
| Final Windows CPython 3.14.10 x64 | CPython 3.12.16 in archive and manual builds. CPython 3.11.18 in manual builds, based on the helper and HTML documentation checks. |
| Final Windows CPython 3.10.x or 3.12.x, x86 or x64 | Existing paths for CPython 3.11.x and 3.12.x. Archive builds require a final target. CPython 3.10.x is available for legacy manual builds. |

Python 3.13 targets require the Windows qualification in PSUB2 step 4. Python 3.10 is end-of-life and excluded from mandatory qualification. [PSUB2 plan](PSUB2-IMPLEMENTATION-PLAN.md) · [Python version status](https://devguide.python.org/versions/)

## Select an executable

Install the Python.org Windows interpreter for the required pair. For the 3.12.16 reference build, use the approved Python.org 3.14.10 x64 installer. A typical executable path is `C:\Program Files\Python314\python.exe`. [Provisioned bootstrap](PSUB1-B2-RESULTS.md#implementation-and-dependency-verification)

In the GUI, enter the path or use **Auto-Detect**. The GUI checks the bootstrap against the selected target and reports both versions. Discovery searches Python installation directories, the launcher and PATH. The manual CLI can use the same discovery. An explicit `-BootstrapPython` path is checked directly. Unattended CLI builds require that path.

Use `where.exe python` or `py -0p` to inspect installed paths. Select the installed `python.exe`. PSUB rejects WindowsApps aliases. [Release runbook](release_runbook.md)
