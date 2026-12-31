"""IS-A display layers, source provenance and bilingual lookup. No topology inferred."""
import csv
import re
import zipfile
from collections import Counter, defaultdict
from functools import lru_cache

from .atlas import ARCHIVE, PARTS, ROI, table, write_json
from .source_flags import label_atlas

SYSTEMS = {"Arterial": "动脉", "Venous": "静脉", "Neural": "神经",
           "Skeletal": "骨骼与软骨", "Muscle": "肌肉与肌腱", "Viscera": "内脏",
           "Surface": "皮肤与毛发", "Other": "其他与待分类"}
# Only direct membership and IS-A lineage count. Broad UI buckets are not FMA assertions.
ROOTS = {
    "Surface": (7163, 54241, 54250, 54237),
    "Arterial": (86187, 50720, 3728),
    "Venous": (86188, 50723, 3729, 14284),
    "Neural": (256237, 83143, 11195, 55676, 45638, 78447, 242770, 62493, 83840),
    "Muscle": (5022, 85453, 10474),
    "Skeletal": (5018, 55107, 10483),
    "Viscera": (12224, 14092, 86212, 71856, 7203, 15737)
}
FALLBACK = {
    "Arterial": r"arter(y|ies|ial)|aorta|palmar arch",
    "Venous": r"\bveins?\b|\bvenous\b|vena cava",
    "Neural": r"nerve|thalamus|neuraxis|spinal cord|cerebral|dura mater|subarachnoid|interventricular foramen|pineal body|tentorium cerebelli",
    "Skeletal": r"cartilage|sternum|manubrium|xiphoid process|tooth|intervertebral disk",
    "Muscle": r"tendon|tendinous|trapezius|lumbricals|interossei|interspinales|intertransversarii|levatores costarum|iliotibial",
    "Viscera": (r"esophagus|stomach|colon|ileo|urinary|urethra|ureter|pancrea|spleen|gallbladder|"
                r"hepatic|hepatovenous segment|liver|duct|appendix|rectum|duodenum|jejunum|intestine|"
                r"tongue|sublingual gland|submandibular gland|thymus|adrenal|prostate|testis|seminal vesicle|epididymis|trachea|pharynx|atrium|"
                r"papillary muscle|wall of ventricle|cavity of .*ventricle|valve|hypophys|pituitary gland")
}
ZH = {3789:"腹主动脉",10951:"下腔静脉",7205:"左肾",7204:"右肾",14753:"左肾动脉",
      14752:"右肾动脉",14336:"左肾静脉",14335:"右肾静脉",4720:"上腔静脉",
      7131:"食管",7148:"胃",7196:"脾脏",7198:"胰腺",7202:"胆囊",7206:"十二指肠",
      7394:"气管",9600:"前列腺",14544:"直肠",15629:"右肾上腺",15630:"左肾上腺",
      15571:"右输尿管",15572:"左输尿管",15900:"膀胱",23130:"右肱骨",23131:"左肱骨",
      24474:"右股骨",24475:"左股骨",14545:"升结肠",14546:"横结肠",14547:"降结肠",
      14542:"阑尾",7163:"皮肤",13365:"肝尾状叶",13889:"垂体",62008:"下丘脑",
      62033:"松果体",258714:"右丘脑",258716:"左丘脑",72713:"右海马",72714:"左海马",
      9457:"心脏·右心房壁",9531:"心脏·左心房壁",13884:"心脏·心室壁",9291:"心脏·右心室腔",
      9466:"心脏·左心室腔",11359:"心脏·右心房腔",9465:"心脏·左心房腔"}
KEYWORDS = [(55676,"脑分段"), (67944,"小脑"), (61820,"大脑半球分段"), (86212,"心脏壁"),
            (12224,"气管支气管树"), (68208,"肺内支气管分段"), (66326,"肺动脉"),
            (66643,"肺静脉"), (14092,"小肠分区"), (9914,"椎骨"), (49893,"冠状动脉"),
            (71856,"胆道分段"), (11195,"神经树分段")]
COORD = "https://dbarchive.biosciencedbc.jp/data/bodyparts3d/LATEST/coordinate_system.png"


def enrich(raw, atlas):
    names, edges = atlas["concepts"], atlas["isa_edges"]
    rep = {x[0]:x[1] for x in table(raw/PARTS)}
    parents = defaultdict(set)
    for p, c in edges:
        parents[c].add(p)

    @lru_cache(None)
    def lineage(key):
        return {key}.union(*(lineage(p) for p in parents[key]))

    empty, differences = [], {}
    with zipfile.ZipFile(raw/ARCHIVE) as z:
        for item in atlas["items"]:
            fj = item["fj"]
            with z.open(item["member"]) as stream:
                start = stream.read(1024).decode("utf-8")
            header = {k.strip():v.strip() for k,v in
                      re.findall(r"^# ([^:\n]+):([^\n]*)", start, re.M)}
            if (header["File ID"] != fj or "Bounds(mm)" not in header or
                    header["Build-up logic"] != "FMA 3.0 is_a"):
                raise ValueError("header mismatch "+fj)
            key = header["Concept ID"]
            aliases = set(item["fma"])
            if key:
                if (key not in aliases or header["Compatibility version"] != "4.0"
                        or header["English name"].lower() != names[key].lower()):
                    raise ValueError("concept mismatch "+fj)
                if rep[key] != header["Representation ID"]:
                    differences[fj] = [header["Representation ID"], rep[key]]
            else:
                empty.append(fj)
                key = max(item["fma"], key=lambda k:len(lineage(k)))
            if fj in ROI and (key != ROI[fj][0] or fj in empty or fj in differences):
                raise ValueError("renal source/side mismatch "+fj)
            if not lineage(key) <= aliases:
                raise ValueError("incomplete ancestry "+fj)
            name = names[key]
            layer, basis = "Other", "unresolved"
            for category, roots in ROOTS.items():
                match = next(("FMA"+str(i) for i in roots if "FMA"+str(i) in aliases), None)
                if match:
                    layer, basis = category, match
                    break
            if layer == "Other":
                for category, pattern in FALLBACK.items():
                    if re.search(pattern, name.lower()):
                        layer, basis = category, "name_hint"
                        break
            terms = [ZH[int(key[3:])]] if int(key[3:]) in ZH else []
            terms += [zh for k,zh in KEYWORDS if "FMA"+str(k) in aliases]
            if "hepatovenous segment" in name:
                terms.append("肝段（按肝静脉分区） "+name.split()[-1].upper())
            if "valve" in name and layer == "Viscera":
                terms.append("心脏瓣膜")
            item.update(primary=key, name=name, system=layer, system_basis=basis,
                        zh=" / ".join(terms), header_fma=header["Concept ID"] or None,
                        representation_id=rep[key])
    exceptions = label_atlas(atlas["items"])
    atlas.update(source_units="mm", axes=["left","posterior","superior"],
                 coordinate_source=COORD, version="BodyParts3D 4.0 IS-A 99%",
                 system_labels=SYSTEMS,
                 audit=dict(source_exceptions=exceptions, concepts=len(names), edges=len(edges),
                            links=sum(len(i["fma"]) for i in atlas["items"]),
                            m_suffix=sum(i["fj"].endswith("M") for i in atlas["items"]),
                            empty_headers=empty, bp_header_vs_table=differences,
                            unclassified=[i["fj"] for i in atlas["items"] if i["system"]=="Other"],
                            layers=dict(Counter(i["system"] for i in atlas["items"]))))
    return atlas


def export_lookup(atlas, out):
    write_json(out/"source_audit.json", atlas["audit"])
    with (out/"organs.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        w = csv.writer(stream, lineterminator="\n")
        w.writerow(["FJ","系统","中文检索词","English","FMA","BP","分类依据","FMA aliases","来源警告","关联FJ"])
        for item in atlas["items"]:
            w.writerow([item["fj"], SYSTEMS[item["system"]], item["zh"], item["name"],
                        item["primary"], item["representation_id"], item["system_basis"],
                        " ".join(item["fma"]), item.get("source_warning", {}).get("kind", ""),
                        item.get("source_warning", {}).get("related_fj", "")])
