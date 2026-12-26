#!/usr/bin/env python3
"""Manual Linux build of Magic.TXD from its Code::Blocks .cbp projects.

Mimics the .cbp settings (global compiler options, UnitsGlob sources,
initscript defines/includes) but links the *system* Qt 5.15 instead of
building Qt from vendor sources. Output: build_manual/output/magic-txd
with resources/, languages/, data/ copied next to it.
"""
import glob
import os
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(HERE)  # MagicTXD/src root
OBJ = os.path.join(HERE, "obj")
LIB = os.path.join(HERE, "lib")
OUT = os.path.join(HERE, "output")
CXX = os.environ.get("CXX", "g++")
CC = os.environ.get("CC", "gcc")
JOBS = os.cpu_count() or 4
BASE_CXX = ["-O2", "-fPIC", "-Wno-invalid-offsetof", "-std=gnu++2a", "-w"]
BASE_C = ["-O2", "-fPIC", "-w"]


def parse_cbp(path):
    """Return (options, include_dirs, source_files) from a .cbp file."""
    root = ET.parse(path).getroot()
    proj = root.find("Project")
    cbp_dir = os.path.dirname(path)
    options, incdirs = [], []
    comp = proj.find("Compiler")
    if comp is not None:
        for add in comp.findall("Add"):
            if "option" in add.attrib:
                options.extend(add.attrib["option"].split())
            if "directory" in add.attrib:
                incdirs.append(os.path.normpath(
                    os.path.join(cbp_dir, add.attrib["directory"])))
    sources = []
    for unit in proj.findall("Unit"):
        fn = unit.attrib.get("filename")
        if fn:
            sources.append(os.path.normpath(os.path.join(cbp_dir, fn)))
    for ug in proj.findall("UnitsGlob"):
        d = os.path.normpath(os.path.join(
            cbp_dir, ug.attrib["directory"].replace("\\", "/")))
        wild = ug.attrib.get("wildcard", "*.cpp")
        rec = ug.attrib.get("recursive", "0") == "1"
        pat = os.path.join(d, "**", wild) if rec else os.path.join(d, wild)
        for f in sorted(glob.glob(pat, recursive=rec)):
            if f.endswith((".cpp", ".c", ".cxx")):
                sources.append(f)
    return options, incdirs, sorted(set(sources))


def compile_one(task):
    src, obj, cmd = task
    os.makedirs(os.path.dirname(obj), exist_ok=True)
    r = subprocess.run(cmd + ["-c", src, "-o", obj],
                       capture_output=True, text=True)
    if r.returncode != 0:
        return (src, r.stderr[-3000:])
    return (src, None)


def build_lib(name, cbp_rel, extra_defines=(), extra_includes=(), extra_opts=()):
    cbp = os.path.join(SRC, cbp_rel)
    options, incdirs, sources = parse_cbp(cbp)
    incdirs += [os.path.normpath(os.path.join(os.path.dirname(cbp), d))
                for d in extra_includes]
    tasks = []
    objs = []
    for srcf in sources:
        stem = os.path.splitext(os.path.basename(srcf))[0]
        obj = os.path.join(OBJ, name, os.path.relpath(srcf, SRC).replace("/", "_") + ".o")
        objs.append(obj)
        if srcf.endswith(".c"):
            cmd = [CC] + BASE_C
        else:
            cmd = [CXX] + BASE_CXX
        cmd += options + list(extra_opts) + list(extra_defines)
        for d in incdirs:
            if os.path.isdir(d):
                cmd.append("-I" + d)
        tasks.append((srcf, obj, cmd))
    print("[%s] %d sources" % (name, len(tasks)), flush=True)
    with ThreadPoolExecutor(max_workers=JOBS) as ex:
        for srcf, err in ex.map(compile_one, tasks):
            if err:
                print("FAIL %s\n%s" % (srcf, err))
                sys.exit(1)
    libpath = os.path.join(LIB, "lib%s.a" % name)
    os.makedirs(LIB, exist_ok=True)
    subprocess.run(["ar", "rcs", libpath] + objs, check=True)
    print("[%s] -> %s" % (name, libpath), flush=True)
    return libpath


def main():
    os.makedirs(OBJ, exist_ok=True)
    V = SRC
    libs = {}
    libs["zlib"] = build_lib("zlib", "vendor/zlib/build/zlib.cbp",
                             extra_defines=["-DZ_SOLO_NOMEMHLP"])
    libs["libjpeg"] = build_lib("libjpeg", "vendor/libjpeg/build/libjpeg.cbp")
    libs["libpng"] = build_lib("libpng", "vendor/libpng/build/libpng.cbp")
    libs["natexec"] = build_lib(
        "natexec", "vendor/NativeExecutive/build/NativeExecutive.cbp",
        extra_defines=[
            "-DNATEXEC_FIRST_ENTRY_POINT",
            # NATEXEC_GLOBALMEM_OVERRIDE intentionally omitted: with the
            # archive symbols hidden from the dynamic table (see the
            # --exclude-libs link flag below), interposing malloc/new
            # only inside the executable creates mixed allocators -
            # objects allocated by exe code and freed by QtWidgets via
            # the system operator delete corrupt the heap (observed
            # double-free abort in AboutDialog::~AboutDialog when the
            # welcome dialog is closed). Use the system allocator
            # consistently; natexec's explicit allocators are unaffected.
            # NATEXEC_ENABLE_PTHREADS_IMPLEMENTATION intentionally omitted:
            # natexec's private pthread layer only supports glibc 2.31/2.32
            # (__libc_pthread_init, removed in modern glibc). Use system
            # glibc pthreads (merged into libc since 2.34) instead.
            "-DNATEXEC_LINUX_THREAD_SELF_CLEANUP",
            "-DNATEXEC_LINUX_TSC_USE_DUMMY_TLD"],
        extra_opts=["-fno-stack-protector"])
    libs["fs"] = build_lib(
        "fs", "vendor/FileSystem/build/FileSystem.cbp",
        extra_defines=["-DFILESYS_ENABLE_ZIP", "-DFILESYS_MULTI_THREADING",
                       "-DFILESYS_DEFAULT_ENABLE_RAWFILE_BUFFERING"],
        extra_includes=["../../zlib/include",
                        "../../NativeExecutive/include/NativeExecutive"])
    libs["gtaconfig"] = build_lib("gtaconfig", "vendor/gtaconfig/build/gtaconfig.cbp")
    libs["CompressonatorLib"] = build_lib(
        "CompressonatorLib",
        "vendor/rwlib/vendor/amdtc/Compressonator/Linux/CompressonatorLib.cbp",
        extra_opts=["-std=gnu++14"])
    libs["imagequant"] = build_lib(
        "imagequant", "vendor/rwlib/vendor/libimagequant/build/libimagequant.cbp")
    libs["tiff"] = build_lib(
        "tiff", "vendor/rwlib/vendor/libtiff/build/libtiff.cbp")
    libs["squish"] = build_lib(
        "squish", "vendor/rwlib/vendor/squish-1.11/build/squish.cbp")
    libs["rwlib"] = build_lib(
        "rwlib", "vendor/rwlib/build/rwlib.cbp",
        extra_defines=["-DRWLIB_INCLUDE_PNG_IMAGING", "-DRWLIB_INCLUDE_JPEG_IMAGING",
                       "-DRWLIB_INCLUDE_TIFF_IMAGING", "-DRWLIB_ENABLE_THREADING"],
        extra_includes=["../../libpng/include", "../../libjpeg/src",
                        "../../libtiff/libtiff", "../../NativeExecutive/include"])

    # ---- magic-txd itself ----
    options, incdirs, sources = parse_cbp(os.path.join(SRC, "build/magic-txd.cbp"))
    qt_inc = ["/usr/include/qt", "/usr/include/qt5",
              "/usr/include/qt/QtCore", "/usr/include/qt/QtGui", "/usr/include/qt/QtWidgets",
              "/usr/include/qt5/QtCore", "/usr/include/qt5/QtGui", "/usr/include/qt5/QtWidgets",
              # Debian/Ubuntu multiarch layout
              "/usr/include/x86_64-linux-gnu/qt5",
              "/usr/include/x86_64-linux-gnu/qt5/QtCore",
              "/usr/include/x86_64-linux-gnu/qt5/QtGui",
              "/usr/include/x86_64-linux-gnu/qt5/QtWidgets"]
    # Qt private headers live under a versioned dir, e.g.
    # /usr/include/qt/QtCore/5.15.19/QtCore/private/qabstractfileengine_p.h
    for pat in ("/usr/include/qt/QtCore/*", "/usr/include/qt5/QtCore/*",
                "/usr/include/qt/QtGui/*", "/usr/include/qt/QtWidgets/*",
                "/usr/include/x86_64-linux-gnu/qt5/QtCore/*",
                "/usr/include/x86_64-linux-gnu/qt5/QtGui/*",
                "/usr/include/x86_64-linux-gnu/qt5/QtWidgets/*"):
        qt_inc += sorted(glob.glob(pat))
    incdirs += qt_inc
    tasks, objs = [], []
    for srcf in sources:
        obj = os.path.join(OBJ, "magic-txd",
                           os.path.relpath(srcf, SRC).replace("/", "_") + ".o")
        objs.append(obj)
        cmd = [CXX] + BASE_CXX + options + ["-DQT_WIDGETS_LIB", "-DQT_GUI_LIB", "-DQT_CORE_LIB"]
        for d in incdirs:
            if os.path.isdir(d):
                cmd.append("-I" + d)
        tasks.append((srcf, obj, cmd))
    print("[magic-txd] %d sources" % len(tasks), flush=True)
    with ThreadPoolExecutor(max_workers=JOBS) as ex:
        for srcf, err in ex.map(compile_one, tasks):
            if err:
                print("FAIL %s\n%s" % (srcf, err))
                sys.exit(1)

    os.makedirs(OUT, exist_ok=True)
    exe = os.path.join(OUT, "magic-txd")
    link_libs = [libs[k] for k in ("rwlib", "gtaconfig", "fs", "natexec",
                                    "CompressonatorLib", "imagequant", "tiff",
                                    "squish", "libjpeg", "libpng", "zlib")]
    qtlibs = ["-lQt5Widgets", "-lQt5Gui", "-lQt5Core", "-lpthread", "-ldl"]
    # --exclude-libs,ALL: keep symbols from static archives (vendored
    # zlib/libpng, natexec malloc interpositions) out of the dynamic
    # symbol table. Exporting them interposes the system libz/libpng
    # used by Qt plugins and crashes in inflate() (observed after a
    # system update routed Kvantum/Qt resource loading through zlib).
    excl = ["-Wl,--exclude-libs,ALL"]
    cmd = [CXX, "-O2", "-fPIC", "-o", exe, "-Wl,-e,_start_natexec"] + excl + objs + link_libs + qtlibs
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print("link with _start_natexec failed, retry plain:\n", r.stderr[-2000:])
        cmd2 = [CXX, "-O2", "-fPIC", "-o", exe] + excl + objs + link_libs + qtlibs
        r2 = subprocess.run(cmd2, capture_output=True, text=True)
        if r2.returncode != 0:
            print("LINK FAIL\n", r2.stderr[-3000:])
            sys.exit(1)
        print("linked plain")
    else:
        print("linked with _start_natexec entry")
    for d in ("resources", "languages", "data", "thumbnail"):
        srcd = os.path.join(SRC, d)
        dstd = os.path.join(OUT, d)
        if os.path.isdir(srcd) and not os.path.exists(dstd):
            shutil.copytree(srcd, dstd)
    print("DONE ->", exe)


if __name__ == '__main__':
    main()
