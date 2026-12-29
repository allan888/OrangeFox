#!/usr/bin/env python3
"""Idempotent patches for OrangeFox bootable/recovery GUI bugs on PD2339."""
from pathlib import Path
import sys


def patch_battery(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    old = "gr_blit(finalImage->GetResource(), 0, 0, mRenderW, mRenderH,"
    new = "gr_blit(finalImage->GetResource(), 0, 0, finalImage->GetWidth(), finalImage->GetHeight(),"
    if new in text:
        print(f"battery.cpp: already patched ({path})")
        return
    if old not in text:
        raise SystemExit(f"battery.cpp: target gr_blit line not found in {path}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    print(f"battery.cpp: patched ({path})")


def patch_gui_ors(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    marker = "/* PD2339_ORS_FIX */"
    if marker in text:
        print(f"gui.cpp: already patched ({path})")
        return

    old_done = """static void ors_command_done()
{
\tgui_set_FILE(NULL);
\tfclose(orsout);
\torsout = NULL;

\tif (DataManager::GetIntValue("tw_page_done") == 0) {
\t\t// The select function will return ready to read and the
\t\t// read function will return errno 19 no such device unless
\t\t// we set everything up all over again.
\t\tclose(ors_read_fd);
\t\tsetup_ors_command();
\t}
}"""

    new_done = """static void ors_command_done()
{
\t/* PD2339_ORS_FIX */
\tgui_set_FILE(NULL);
\tFILE* old_orsout = orsout;
\torsout = NULL;

\tif (DataManager::GetIntValue("tw_page_done") == 0) {
\t\t// Recreate FIFOs before closing old_orsout so rapid back-to-back
\t\t// `twrp xset` calls cannot race against unlink/mkfifo.
\t\tclose(ors_read_fd);
\t\tsetup_ors_command();
\t}
\tif (old_orsout)
\t\tfclose(old_orsout);
}"""

    old_busy = """\t\tif (DataManager::GetIntValue("tw_busy") != 0) {
\t\t\tfputs("Failed, operation in progress\\n", orsout);
\t\t\tLOGINFO("Command cannot be performed, operation in progress.\\n");
\t\t\tfclose(orsout);
\t\t} else {"""

    new_busy = """\t\tif (strlen(command) > 5 && strncmp(command, "xset ", 5) == 0) {
\t\t\tchar* xsetcom = &command[5];
\t\t\tstd::string setst = string(xsetcom);
\t\t\tstring varName = setst.substr(0, setst.find('='));
\t\t\tstring value = setst.substr(setst.find('=') + 1, string::npos);

\t\t\tDataManager::GetValue(value, value);
\t\t\tDataManager::SetValue(varName, value);
\t\t\tors_command_done();
\t\t} else if (DataManager::GetIntValue("tw_busy") != 0) {
\t\t\tfputs("Failed, operation in progress\\n", orsout);
\t\t\tLOGINFO("Command cannot be performed, operation in progress.\\n");
\t\t\tors_command_done();
\t\t} else {"""

    if old_done not in text:
        raise SystemExit(f"gui.cpp: ors_command_done target not found in {path}")
    if old_busy not in text:
        raise SystemExit(f"gui.cpp: tw_busy target not found in {path}")

    text = text.replace(old_done, new_done, 1).replace(old_busy, new_busy, 1)
    path.write_text(text, encoding="utf-8")
    print(f"gui.cpp: patched ({path})")


def patch_rmmanager(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    old_ksu = '<action function="ftls">twrp xset rmm_ver=$(%ksu_path%/bin/ksud -V | awk \'{print $2}\')</action>'
    new_ksu = '<action function="ftls">ksud="%ksu_path%/bin/ksud"; [ -x "$ksud" ] || ksud="/data/adb/ksud"; twrp xset rmm_ver=$(timeout 3 "$ksud" -V 2>/dev/null | awk \'{print $2}\')</action>'
    if new_ksu in text:
        print(f"rmmanager.xml: already patched ({path})")
        return
    if old_ksu not in text:
        raise SystemExit(f"rmmanager.xml: target ksud line not found in {path}")
    path.write_text(text.replace(old_ksu, new_ksu, 1), encoding="utf-8")
    print(f"rmmanager.xml: patched ({path})")


def main() -> None:
    recovery_root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("bootable/recovery")
    patch_battery(recovery_root / "gui/battery.cpp")
    patch_gui_ors(recovery_root / "gui/gui.cpp")
    patch_rmmanager(recovery_root / "gui/theme/portrait_hdpi/pages/rmmanager.xml")


if __name__ == "__main__":
    main()
