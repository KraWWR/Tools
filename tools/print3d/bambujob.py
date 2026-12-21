"""Zlozenie projektu Bambu Studio (.3mf) z ukladu na stole i otwarcie go w Bambu Studio.

Wejscie: czesci z katalogu (binarne STL) + dla kazdej macierz 4x4 (kolumnami) przeksztalcajaca oryginalny STL
w uklad stolu (srodek stolu = 0,0, z = 0 na plycie) + pozycja (px, py) srodka czesci na stole.
Profil (drukarka, proces, filament) pochodzi z Metadata/project_settings.config projektu .3mf pierwszej czesci
(katalog trzyma takie projekty w <katalog>/3mf/<id>.3mf); ustawienia z okna aplikacji nakladane sa na wierzch.
"""
import importlib.util, json, os, re, struct, subprocess, sys, time, zipfile
from xml.sax.saxutils import escape

HERE = os.path.dirname(os.path.abspath(__file__))
BED = 256.0   # X1C / P1 / A1: 256 x 256 mm; srodek stolu w Bambu Studio = (128, 128)
APP_TAG = "BambuStudio-02.06.01.55"

CT = ('<?xml version="1.0" encoding="UTF-8"?>\n<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">\n'
      ' <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>\n'
      ' <Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>\n</Types>\n')
RELS = ('<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n'
        ' <Relationship Target="/3D/3dmodel.model" Id="rel-1" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>\n</Relationships>\n')


def read_stl(path):
    d = open(path, "rb").read()
    n = struct.unpack_from("<I", d, 80)[0]
    if len(d) < 84 or 84 + 50 * n != len(d): raise ValueError("obslugiwany jest tylko binarny STL")
    return [r[3:12] for r in struct.iter_unpack("<12fH", d[84:])]


def mesh_xml(tris, m, px, py):
    """Siatka po przeksztalceniu m (16 liczb, kolumnami), wzgledem srodka czesci (px, py); wspolne wierzcholki scalone."""
    idx, verts, faces = {}, [], []
    for t in tris:
        f = []
        for k in range(0, 9, 3):
            x, y, z = t[k], t[k + 1], t[k + 2]
            X = m[0] * x + m[4] * y + m[8] * z + m[12] - px
            Y = m[1] * x + m[5] * y + m[9] * z + m[13] - py
            Z = m[2] * x + m[6] * y + m[10] * z + m[14]
            key = (round(X, 4), round(Y, 4), round(Z, 4))
            i = idx.get(key)
            if i is None: i = idx[key] = len(verts); verts.append(key)
            f.append(i)
        if f[0] != f[1] and f[1] != f[2] and f[0] != f[2]: faces.append(f)
    vx = "".join(f'     <vertex x="{a:.4f}" y="{b:.4f}" z="{c:.4f}"/>\n' for a, b, c in verts)
    fx = "".join(f'     <triangle v1="{a}" v2="{b}" v3="{c}"/>\n' for a, b, c in faces)
    return f"   <mesh>\n    <vertices>\n{vx}    </vertices>\n    <triangles>\n{fx}    </triangles>\n   </mesh>\n", len(faces)


def patch_settings(raw, S, sup_on):
    """Nakladane tylko ustawienia, ktore uzytkownik wybral w aplikacji; reszta zostaje jak w profilu czesci."""
    try: cfg = json.loads(raw)
    except Exception: return raw
    if S.get("layer"): cfg["layer_height"] = str(S["layer"]).replace(",", ".")
    if S.get("walls"): cfg["wall_loops"] = str(int(S["walls"]))
    if S.get("infm") == "c":
        cfg["sparse_infill_density"] = f"{int(S.get('inf', 15))}%"
        if S.get("pat") in ("gyroid", "grid", "rectilinear"): cfg["sparse_infill_pattern"] = S["pat"]
    if S.get("sup") != "auto" or sup_on:
        cfg["enable_support"] = "1" if (S.get("sup") == "on" or (S.get("sup") == "auto" and sup_on)) else "0"
        if cfg["enable_support"] == "1" and S.get("supt") in ("tree", "normal"): cfg["support_type"] = S["supt"] + "(auto)"
    return json.dumps(cfg, indent=4, ensure_ascii=False).encode()


def source_project(model_dir, mid):
    p = os.path.join(model_dir, "3mf", mid + ".3mf")
    if not os.path.isfile(p): return None
    try:
        with zipfile.ZipFile(p) as z: return z.read("Metadata/project_settings.config")
    except Exception:
        return None


def build(parts, settings, out_path, project_settings=None, plate_label=""):
    """parts: [{name, stl, m, px, py}] -> zapisuje projekt .3mf w out_path; zwraca liczbe trojkatow."""
    objs, items, cfg_objs, cfg_inst, total = [], [], [], [], 0
    for i, p in enumerate(parts, 1):
        xml, nf = mesh_xml(read_stl(p["stl"]), p["m"], p["px"], p["py"]); total += nf
        name = escape(p["name"], {'"': "&quot;"})
        objs.append(f'  <object id="{i}" type="model">\n{xml}  </object>\n')
        items.append(f'  <item objectid="{i}" transform="1 0 0 0 1 0 0 0 1 {BED / 2 + p["px"]:.4f} {BED / 2 + p["py"]:.4f} 0" printable="1"/>\n')
        cfg_objs.append(f'  <object id="{i}">\n    <metadata key="name" value="{name}"/>\n    <metadata key="extruder" value="1"/>\n'
                        f'    <part id="1" subtype="normal_part">\n      <metadata key="name" value="{name}"/>\n'
                        f'      <metadata key="matrix" value="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"/>\n    </part>\n  </object>\n')
        cfg_inst.append(f'    <model_instance>\n      <metadata key="object_id" value="{i}"/>\n      <metadata key="instance_id" value="0"/>\n'
                        f'      <metadata key="identify_id" value="{100 + i}"/>\n    </model_instance>\n')
    model = ('<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" '
             'xmlns:BambuStudio="http://schemas.bambulab.com/package/2021">\n'
             f' <metadata name="Application">{APP_TAG}</metadata>\n <metadata name="BambuStudio:3mfVersion">1</metadata>\n'
             f' <metadata name="Title">Druk 3D {escape(plate_label)}</metadata>\n <metadata name="CreationDate">{time.strftime("%Y-%m-%d")}</metadata>\n'
             ' <resources>\n' + "".join(objs) + ' </resources>\n <build>\n' + "".join(items) + ' </build>\n</model>\n')
    cfg = ('<?xml version="1.0" encoding="UTF-8"?>\n<config>\n' + "".join(cfg_objs) +
           '  <plate>\n    <metadata key="plater_id" value="1"/>\n    <metadata key="plater_name" value=""/>\n    <metadata key="locked" value="false"/>\n'
           + "".join(cfg_inst) + '  </plate>\n</config>\n')
    tmp = out_path + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", CT); z.writestr("_rels/.rels", RELS)
        z.writestr("3D/3dmodel.model", model); z.writestr("Metadata/model_settings.config", cfg)
        if project_settings: z.writestr("Metadata/project_settings.config", project_settings)
    os.replace(tmp, out_path)
    return total


def bambu_cmd():
    spec = importlib.util.spec_from_file_location("bambu_launch", os.path.join(os.path.dirname(HERE), "bambu", "launch.py"))
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod.find()


def open_in_bambu(path):
    cmd = bambu_cmd()
    if not cmd: return False
    subprocess.Popen(cmd + [path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return True


def safe_name(s):
    return re.sub(r"[^A-Za-z0-9._-]+", "_", s)[:60] or "czesc"
