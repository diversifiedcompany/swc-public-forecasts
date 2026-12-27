"""Trial only: full render of one desk from the hyperbole sample edition."""
import importlib, json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
m = importlib.import_module("crew-hourly")
src, index, work, models = pathlib.Path(sys.argv[1]), int(sys.argv[2]), pathlib.Path(sys.argv[3]), pathlib.Path(sys.argv[4])
root = work / "edition"; root.mkdir(parents=True, exist_ok=True)
(root / "edition.json").write_text(src.read_text())
try:
    m.render(root, index, work / "out", models)
except BaseException:
    import traceback
    for line in traceback.format_exc().strip().splitlines()[-12:]:
        print("::error::" + line.replace("%", "%25"), flush=True)
    raise
