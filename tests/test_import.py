"""Import aus einem alten Ladebuch: neue Einträge, Überspringen und Aktualisieren über den import_key (Methode einzeln aus vehicle.py geladen)."""
import ast, pathlib, uuid

src = ast.parse((pathlib.Path(__file__).parent.parent / "custom_components" / "drive_energy_doc" / "vehicle.py").read_text(encoding="utf-8"))
cls = next(n for n in src.body if isinstance(n, ast.ClassDef) and n.name == "Vehicle")
ns = {"uuid": uuid}
for n in cls.body:
    if isinstance(n, ast.FunctionDef) and n.name == "import_entries":
        exec(compile(ast.fix_missing_locations(ast.Module(body=[n], type_ignores=[])), "vehicle_part", "exec"), ns)
    if isinstance(n, ast.Assign) and n.targets[0].id == "IMPORT_KEYS":
        ns["IMPORT_KEYS"] = ast.literal_eval(n.value)


class V:
    IMPORT_KEYS = ns["IMPORT_KEYS"]
    import_entries = ns["import_entries"]
    def __init__(self): self.data = {"entries": []}
    def _save(self): pass
    def _notify_entities(self): pass


def test_import_update_by_key():
    v = V()
    it = {"import_key": "lb:1", "ts": 100, "quantity": 10, "total": 0.8, "solar_pct": 0, "note": "a"}
    assert v.import_entries([it]) == {"added": 1, "skipped": 0, "updated": 0}
    e = v.data["entries"][0]
    e["photos"].append("x.jpg")
    assert v.import_entries([it]) == {"added": 0, "skipped": 1, "updated": 0}
    r = v.import_entries([dict(it, solar_pct=100, note="b")], update=True)
    assert r == {"added": 0, "skipped": 0, "updated": 1}
    assert len(v.data["entries"]) == 1 and e["solar_pct"] == 100 and e["note"] == "b" and e["photos"] == ["x.jpg"] and e["total"] == 0.8
    e["import_warn"] = "w"
    v.import_entries([{"import_key": "lb:1", "solar_pct": 50}], update=True)   # nicht mitgeschickte Felder bleiben
    assert e["import_warn"] == "w" and e["solar_pct"] == 50
    v.import_entries([{"import_key": "lb:1", "import_warn": None}], update=True)   # leer mitgeschickt = entfernen
    assert "import_warn" not in e
