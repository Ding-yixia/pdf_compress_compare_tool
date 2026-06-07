from __future__ import annotations

from pathlib import Path
from collections import Counter, defaultdict
import hashlib
import re
import zlib

from .utils import file_size, sha256_file

MAX_PARSE_BYTES = 512 * 1024 * 1024
OBJ_RE = re.compile(rb"(?P<num>\d+)\s+(?P<gen>\d+)\s+obj\b(?P<body>.*?)\bendobj\b", re.S)
STREAM_RE = re.compile(rb"<<(?P<dict>.*?)>>\s*stream\r?\n(?P<stream>.*?)\r?\nendstream", re.S)
NAME_RE = re.compile(rb"/([A-Za-z0-9_.+#-]+)")
FILTER_RE = re.compile(rb"/Filter\s*(?:/\s*([A-Za-z0-9_.+#-]+)|\[(.*?)\])", re.S)
LENGTH_RE = re.compile(rb"/Length\s+(\d+)")
TYPE_RE = re.compile(rb"/Type\s*/([A-Za-z0-9_.+#-]+)")
SUBTYPE_RE = re.compile(rb"/Subtype\s*/([A-Za-z0-9_.+#-]+)")


def extract_pdf_metrics(path) -> dict:
    if not path:
        return _empty("")
    p = Path(path)
    if not p.exists() or not p.is_file():
        return _empty(str(p))

    size = file_size(p)
    data = _read_pdf_bytes(p)
    if not data:
        return _empty(str(p), size=size)

    objects = list(_iter_objects(data))
    object_count = len(objects)
    xref_count = len(re.findall(rb"\bxref\b", data))
    trailer_count = len(re.findall(rb"\btrailer\b", data))
    is_linearized = int(bool(re.search(rb"/Linearized\s+[\d.]+", data)))
    is_encrypted = int(bool(re.search(rb"/Encrypt\b", data)))

    type_counts = Counter()
    subtype_counts = Counter()
    object_categories = Counter()
    filters = Counter()
    stream_hashes: dict[str, list[int]] = defaultdict(list)

    page_count = 0
    page_tree_count = 0
    catalog_count = 0
    resource_dict_count = 0
    outline_count = 0
    annotation_count = 0
    font_descriptor_count = 0
    embedded_file_count = 0
    image_xobject_count = 0
    form_xobject_count = 0
    objstm_count = 0
    metadata_count = 0
    content_stream_count = 0
    image_count = 0
    font_count = 0
    xobject_count = 0

    stream_count = 0
    stream_raw_bytes_total = 0
    declared_stream_length_total = 0
    estimated_uncompressed_stream_bytes = 0

    for obj in objects:
        body = obj["body"]
        obj_type = _first_match(TYPE_RE, body)
        subtype = _first_match(SUBTYPE_RE, body)
        if obj_type:
            type_counts[obj_type] += 1
        if subtype:
            subtype_counts[subtype] += 1

        category = _classify_object(body, obj_type, subtype)
        object_categories[category] += 1

        if obj_type == "Page":
            page_count += 1
        elif obj_type == "Pages":
            page_tree_count += 1
        elif obj_type == "Catalog":
            catalog_count += 1
        elif obj_type == "Outlines":
            outline_count += 1
        elif obj_type == "Annot" or b"/Annots" in body:
            annotation_count += 1
        elif obj_type == "Metadata" or subtype == "XML":
            metadata_count += 1
        if obj_type == "ObjStm":
            objstm_count += 1
        if b"/Resources" in body:
            resource_dict_count += 1
        if b"/Contents" in body:
            content_stream_count += 1
        if b"/FontDescriptor" in body:
            font_descriptor_count += 1
        if b"/EmbeddedFile" in body:
            embedded_file_count += 1
        if b"/Font" in body:
            font_count += 1
        if b"/XObject" in body:
            xobject_count += 1
        if subtype == "Image":
            image_count += 1
            image_xobject_count += 1
        if subtype == "Form":
            form_xobject_count += 1

        stream_match = re.search(rb"\bstream\r?\n(?P<stream>.*?)\r?\nendstream", body, re.S)
        if stream_match:
            stream_count += 1
            stream_data = stream_match.group("stream")
            raw_len = len(stream_data)
            stream_raw_bytes_total += raw_len
            declared = _int_match(LENGTH_RE, body)
            declared_stream_length_total += declared or raw_len
            for f in _extract_filters(body):
                filters[f] += 1
            digest = hashlib.sha256(stream_data).hexdigest()
            stream_hashes[digest].append(raw_len)
            estimated_uncompressed_stream_bytes += _estimate_uncompressed_size(stream_data, body, raw_len)

    duplicate_stream_groups = 0
    duplicate_stream_waste_bytes = 0
    for lengths in stream_hashes.values():
        if len(lengths) > 1:
            duplicate_stream_groups += 1
            duplicate_stream_waste_bytes += sum(lengths) - max(lengths)

    # Fallback counts for malformed PDFs where obj/endobj is not easy to parse.
    if object_count == 0:
        object_count = len(re.findall(rb"\b\d+\s+\d+\s+obj\b", data))
    if page_count == 0:
        page_count = max(0, len(re.findall(rb"/Type\s*/Page\b", data)) - len(re.findall(rb"/Type\s*/Pages\b", data)))
    if stream_count == 0:
        stream_count = len(re.findall(rb"\bstream\r?\n", data))

    risk_flags = _risk_flags(
        size=size,
        page_count=page_count,
        object_count=object_count,
        stream_count=stream_count,
        image_count=image_count,
        font_count=font_count,
        duplicate_stream_waste_bytes=duplicate_stream_waste_bytes,
        is_encrypted=bool(is_encrypted),
        is_linearized=bool(is_linearized),
        objstm_count=objstm_count,
        filters=filters,
    )

    estimated_categories = _estimate_size_categories(
        size=size,
        image_count=image_count,
        font_count=font_count,
        form_xobject_count=form_xobject_count,
        metadata_count=metadata_count,
        content_stream_count=content_stream_count,
        object_categories=object_categories,
        stream_raw_bytes_total=stream_raw_bytes_total,
        duplicate_stream_waste_bytes=duplicate_stream_waste_bytes,
    )

    # 页面级对象分布分析（含字节估算）
    per_page_metrics = _extract_per_page_metrics(objects, page_count, {
        "size": size,
        "estimated_categories": estimated_categories,
        "image_count": image_count,
        "font_count": font_count,
        "xobject_count": xobject_count,
        "form_xobject_count": form_xobject_count,
        "metadata_count": metadata_count,
        "content_stream_count": content_stream_count,
        "annotation_count": annotation_count,
        "objstm_count": objstm_count,
        "stream_raw_bytes_total": stream_raw_bytes_total,
        "duplicate_stream_waste_bytes": duplicate_stream_waste_bytes,
        "object_categories": object_categories,
        "page_tree_count": page_tree_count,
        "catalog_count": catalog_count,
        "resource_dict_count": resource_dict_count,
        "font_descriptor_count": font_descriptor_count,
        "embedded_file_count": embedded_file_count,
    })

    return {
        "path": str(p),
        "size_bytes": size,
        "sha256": sha256_file(p),
        "page_count": page_count,
        "object_count": object_count,
        "stream_count": stream_count,
        "image_count": image_count,
        "font_count": font_count,
        "xobject_count": xobject_count,
        "metadata_count": metadata_count,
        "content_stream_count": content_stream_count,
        "resource_dict_count": resource_dict_count,
        "page_tree_count": page_tree_count,
        "catalog_count": catalog_count,
        "outline_count": outline_count,
        "annotation_count": annotation_count,
        "form_xobject_count": form_xobject_count,
        "image_xobject_count": image_xobject_count,
        "font_descriptor_count": font_descriptor_count,
        "embedded_file_count": embedded_file_count,
        "xref_count": xref_count,
        "trailer_count": trailer_count,
        "objstm_count": objstm_count,
        "is_linearized": is_linearized,
        "is_encrypted": is_encrypted,
        "stream_raw_bytes_total": stream_raw_bytes_total,
        "declared_stream_length_total": declared_stream_length_total,
        "estimated_uncompressed_stream_bytes": estimated_uncompressed_stream_bytes,
        "duplicate_stream_groups": duplicate_stream_groups,
        "duplicate_stream_waste_bytes": duplicate_stream_waste_bytes,
        "filters": dict(filters),
        "object_categories": dict(object_categories),
        "risk_flags": risk_flags,
        "estimated_categories": estimated_categories,
        "per_page_metrics": per_page_metrics,
    }


def _extract_per_page_metrics(objects, page_count, total_metrics):
    """
    提取页面级对象分布数据 + 字节级估算。
    
    每个页面跟踪的资源类别（含贡献字节估算）:
    - fonts / font_bytes      字体对象
    - images / image_bytes    图片XObject
    - xobjects / xobj_bytes   XObject (含 Form)
    - content_streams / stream_bytes  内容流
    - metadata / meta_bytes   元数据
    - annotations / annot_bytes  注释/交互
    - objstm / objstm_bytes   对象流
    - resource_dict           资源字典
    - other / other_bytes     其他流/普通间接对象
    """
    ec = total_metrics.get("estimated_categories", {})
    size = total_metrics.get("size", 0)
    # estimated_categories 的值是权重（如 image_count * 260），不是字节
    # 将权重按实际文件大小比例换算为字节估算
    total_weight = sum(ec.values()) or 1
    cat_bytes = {}
    for category, weight in ec.items():
        cat_bytes[category] = int(size * weight / total_weight) if weight > 0 else 0
    # 有实际流数据时，用实际字节覆盖估算
    stream_raw = total_metrics.get("stream_raw_bytes_total", 0)
    if stream_raw > 0 and "内容流" in cat_bytes:
        cat_bytes["内容流"] = min(size, stream_raw)

    pages = []
    page_index = 0
    for obj in objects:
        obj_type = _first_match(TYPE_RE, obj["body"])
        subtype = _first_match(SUBTYPE_RE, obj["body"])
        if obj_type == "Page":
            page_index += 1
            fonts = images = xobjects = forms = 0
            content_streams = metadata = annotations = objstm = 0
            resource_dict = font_descriptor = embedded = 0
            # 解析 Resources 字典
            res_match = re.search(rb"/Resources\s*<<(.*?)>>", obj["body"], re.S | re.DOTALL)
            if res_match:
                res_body = res_match.group(1)
                all_names = NAME_RE.findall(res_body)
                for n in all_names:
                    n_str = n.decode("latin1", errors="ignore")
                    if b"Font" in res_body:
                        fonts = len(NAME_RE.findall(res_body))  # rough
                    if b"XObject" in res_body:
                        xobjects = max(xobjects, res_body.count(b"/XObject"))
                    if b"Image" in res_body:
                        images = max(images, res_body.count(b"/Image"))
                    if b"Form" in res_body:
                        forms = max(forms, res_body.count(b"/Form"))
                # 更精确的计数
                font_sec = re.search(rb"/Font\s*<<(.*?)>>", res_body, re.S)
                if font_sec:
                    fonts = len(NAME_RE.findall(font_sec.group(1)))
                xobj_sec = re.search(rb"/XObject\s*<<(.*?)>>", res_body, re.S)
                if xobj_sec:
                    xobjects = len(NAME_RE.findall(xobj_sec.group(1)))

            if b"/Contents" in obj["body"]:
                content_streams = 1
            if b"/Metadata" in obj["body"] or subtype == "XML":
                metadata = 1
            if b"/Annots" in obj["body"]:
                annotations = obj["body"].count(b"/Annots")
            if b"/Resources" in obj["body"]:
                resource_dict = 1
            if b"/FontDescriptor" in obj["body"]:
                font_descriptor = 1
            if b"/EmbeddedFile" in obj["body"]:
                embedded = 1
            if b"/ObjStm" in obj["body"]:
                objstm = 1

            pages.append({
                "page": page_index,
                # 对象计数
                "fonts": fonts, "images": images, "xobjects": xobjects,
                "form_xobjects": forms,
                "content_streams": content_streams,
                "metadata": metadata, "annotations": annotations,
                "objstm": objstm, "resource_dict": resource_dict,
                "font_descriptor": font_descriptor, "embedded_file": embedded,
                # 字节估算（占位，后续由 _estimate_per_page_bytes 填充）
                "font_bytes": 0, "image_bytes": 0, "xobj_bytes": 0,
                "stream_bytes": 0, "meta_bytes": 0, "annot_bytes": 0,
                "objstm_bytes": 0, "other_bytes": 0, "total_bytes": 0,
            })

    # 如果没有解析到 Page 但 page_count > 0，创建估算数据
    if not pages and page_count > 0:
        for i in range(min(page_count, 100)):
            pages.append({
                "page": i+1, "fonts": 0, "images": 0, "xobjects": 0,
                "form_xobjects": 0, "content_streams": 0, "metadata": 0,
                "annotations": 0, "objstm": 0, "resource_dict": 0,
                "font_descriptor": 0, "embedded_file": 0,
                "font_bytes": 0, "image_bytes": 0, "xobj_bytes": 0,
                "stream_bytes": 0, "meta_bytes": 0, "annot_bytes": 0,
                "objstm_bytes": 0, "other_bytes": 0, "total_bytes": 0,
            })

    # 估算每页字节贡献
    _estimate_per_page_bytes(pages, total_metrics, cat_bytes, size)
    return pages


def _estimate_per_page_bytes(pages, total_metrics, cat_bytes, total_size):
    """根据页面级对象计数，将文件总字节分配到各页的资源类别。"""
    if not pages:
        return
    n_pages = len(pages)

    # 全局总计数
    totals = {
        "fonts": sum(p["fonts"] for p in pages),
        "images": sum(p["images"] for p in pages),
        "xobjects": sum(p["xobjects"] for p in pages),
        "form_xobjects": sum(p["form_xobjects"] for p in pages),
        "content_streams": sum(p["content_streams"] for p in pages),
        "metadata": sum(p["metadata"] for p in pages),
        "annotations": sum(p["annotations"] for p in pages),
        "objstm": sum(p["objstm"] for p in pages),
    }

    # cat_bytes 的键是中文类别名，映射到页面字段
    category_map = [
        ("字体", "font_bytes", "fonts"),
        ("图片", "image_bytes", "images"),
        ("Form XObject", "xobj_bytes", "xobjects"),
        ("内容流", "stream_bytes", "content_streams"),
        ("元数据", "meta_bytes", "metadata"),
    ]

    allocated = 0
    for cat_key, byte_field, page_key in category_map:
        total_b = cat_bytes.get(cat_key, 0)
        if total_b <= 0:
            continue
        total_count = totals.get(page_key, 0) or n_pages
        for p in pages:
            count = p.get(page_key, 0) or (1 if totals.get(page_key, 0) == 0 else 0)
            ratio = count / total_count if total_count else 1.0 / n_pages
            p[byte_field] = int(total_b * ratio)
            allocated += p[byte_field]

    # 剩余字节 = 总大小 - 已分配
    remaining = max(0, total_size - allocated)
    # 剩余部分按注释、对象流等分布
    other_total = totals["annotations"] + totals["objstm"]
    other_total = other_total or n_pages
    for p in pages:
        p_other = p.get("annotations", 0) + p.get("objstm", 0) + 1
        p["annot_bytes"] = int(remaining * p_other / other_total) if other_total else 0
        p["total_bytes"] = (p.get("font_bytes", 0) + p.get("image_bytes", 0) +
                           p.get("xobj_bytes", 0) + p.get("stream_bytes", 0) +
                           p.get("meta_bytes", 0) + p.get("annot_bytes", 0))



def _read_pdf_bytes(path: Path) -> bytes:
    try:
        size = path.stat().st_size
        with path.open("rb") as f:
            if size <= MAX_PARSE_BYTES:
                return f.read()
            # 大文件仍然读取头尾和主体开头，避免内存爆炸；结构估算仍可用。
            head = f.read(MAX_PARSE_BYTES // 2)
            f.seek(max(0, size - MAX_PARSE_BYTES // 2))
            tail = f.read(MAX_PARSE_BYTES // 2)
            return head + b"\n%__TRUNCATED__%\n" + tail
    except OSError:
        return b""


def _iter_objects(data: bytes):
    for m in OBJ_RE.finditer(data):
        yield {
            "num": int(m.group("num")),
            "gen": int(m.group("gen")),
            "body": m.group("body"),
        }


def _first_match(pattern: re.Pattern[bytes], data: bytes) -> str:
    m = pattern.search(data)
    return _decode_name(m.group(1)) if m else ""


def _int_match(pattern: re.Pattern[bytes], data: bytes) -> int:
    m = pattern.search(data)
    if not m:
        return 0
    try:
        return int(m.group(1))
    except Exception:
        return 0


def _decode_name(value: bytes | str | None) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    return value.decode("latin1", errors="ignore").strip()


def _extract_filters(data: bytes) -> list[str]:
    m = FILTER_RE.search(data)
    if not m:
        return ["无Filter"]
    single = m.group(1)
    if single:
        return [_decode_name(single)]
    array = m.group(2) or b""
    names = [_decode_name(x) for x in NAME_RE.findall(array)]
    return names or ["未知Filter"]


def _estimate_uncompressed_size(stream_data: bytes, object_body: bytes, fallback: int) -> int:
    filters = _extract_filters(object_body)
    if any(f in {"FlateDecode", "Fl"} for f in filters):
        try:
            return len(zlib.decompress(stream_data))
        except Exception:
            return fallback
    return fallback


def _classify_object(body: bytes, obj_type: str, subtype: str) -> str:
    if obj_type == "Page":
        return "页面对象"
    if obj_type == "Pages":
        return "页面树"
    if obj_type == "Catalog":
        return "Catalog"
    if subtype == "Image":
        return "图片XObject"
    if subtype == "Form":
        return "Form XObject"
    if obj_type == "Font" or b"/FontDescriptor" in body or b"/BaseFont" in body:
        return "字体对象"
    if obj_type == "Metadata" or subtype == "XML":
        return "元数据"
    if obj_type == "ObjStm":
        return "对象流"
    if obj_type == "Annot" or b"/Subtype /Link" in body or b"/Annots" in body:
        return "注释/交互"
    if b"stream" in body:
        return "其他流对象"
    return "普通间接对象"


def _estimate_size_categories(
    size: int,
    image_count: int,
    font_count: int,
    form_xobject_count: int,
    metadata_count: int,
    content_stream_count: int,
    object_categories: Counter,
    stream_raw_bytes_total: int,
    duplicate_stream_waste_bytes: int,
) -> dict[str, int]:
    weights = {
        "图片": image_count * 260,
        "字体": font_count * 90,
        "Form XObject": form_xobject_count * 120,
        "内容流": max(0, content_stream_count) * 110,
        "元数据": metadata_count * 40,
        "重复流可疑浪费": max(0, duplicate_stream_waste_bytes // 1024),
        "其他对象": max(1, object_categories.get("普通间接对象", 0) + object_categories.get("其他流对象", 0)) * 16,
    }
    total_weight = sum(v for v in weights.values() if v > 0)
    if total_weight <= 0:
        return {"文件体积": size}
    estimated = {k: int(size * v / total_weight) for k, v in weights.items() if v > 0}
    # 如果能统计到流总量，用流数据修正内容流占比，避免完全靠对象数量估算。
    if stream_raw_bytes_total > 0 and size > 0:
        estimated["流数据总量"] = min(size, stream_raw_bytes_total)
    return estimated


def _risk_flags(
    size: int,
    page_count: int,
    object_count: int,
    stream_count: int,
    image_count: int,
    font_count: int,
    duplicate_stream_waste_bytes: int,
    is_encrypted: bool,
    is_linearized: bool,
    objstm_count: int,
    filters: Counter,
) -> list[str]:
    flags: list[str] = []
    if is_encrypted:
        flags.append("加密 PDF：结构解析可能受限")
    if not is_linearized:
        flags.append("非线性化 PDF")
    if page_count and object_count / max(1, page_count) > 120:
        flags.append("单页对象数偏高")
    if page_count and stream_count / max(1, page_count) > 80:
        flags.append("单页流对象数偏高")
    if duplicate_stream_waste_bytes > max(64 * 1024, size * 0.02):
        flags.append("存在明显重复流浪费")
    if image_count > 0 and "DCTDecode" not in filters and "JPXDecode" not in filters and "FlateDecode" in filters:
        flags.append("图片可能未使用 JPEG/JPX 类压缩")
    if font_count > page_count * 10 and page_count > 0:
        flags.append("字体对象数量偏高")
    if objstm_count == 0 and object_count > 1000:
        flags.append("大量对象但未发现对象流")
    return flags


def _empty(path, size: int = 0) -> dict:
    return {
        "path": path,
        "size_bytes": size,
        "sha256": "",
        "page_count": 0,
        "object_count": 0,
        "stream_count": 0,
        "image_count": 0,
        "font_count": 0,
        "xobject_count": 0,
        "metadata_count": 0,
        "content_stream_count": 0,
        "resource_dict_count": 0,
        "page_tree_count": 0,
        "catalog_count": 0,
        "outline_count": 0,
        "annotation_count": 0,
        "form_xobject_count": 0,
        "image_xobject_count": 0,
        "font_descriptor_count": 0,
        "embedded_file_count": 0,
        "xref_count": 0,
        "trailer_count": 0,
        "objstm_count": 0,
        "is_linearized": 0,
        "is_encrypted": 0,
        "stream_raw_bytes_total": 0,
        "declared_stream_length_total": 0,
        "estimated_uncompressed_stream_bytes": 0,
        "duplicate_stream_groups": 0,
        "duplicate_stream_waste_bytes": 0,
        "filters": {},
        "object_categories": {},
        "risk_flags": [],
        "estimated_categories": {},
        "per_page_metrics": [],
    }
