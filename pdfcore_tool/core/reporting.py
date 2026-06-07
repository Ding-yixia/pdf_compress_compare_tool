from __future__ import annotations

import json
from .database import Database


def run_chart_rows(db: Database, run_id: int) -> list[dict]:
    rows = []
    for r in db.file_results(run_id):
        rows.append({
            "id": int(r["id"]),
            "title": r["filename"],
            "subtitle": r["conclusion"],
            "slices": [
                {"label": "原始PDF", "value": int(r["source_size"] or 0)},
                {"label": "PDFCore", "value": int(r["pdfcore_size"] or 0)},
                {"label": "PDFelement", "value": int(r["pdfelement_size"] or 0)},
            ],
            "metrics": {
                "source_size": int(r["source_size"] or 0),
                "pdfcore_size": int(r["pdfcore_size"] or 0),
                "pdfelement_size": int(r["pdfelement_size"] or 0),
                "saved_bytes": int(r["pdfcore_saved_bytes"] or 0),
                "compression_rate": float(r["pdfcore_compression_rate"] or 0),
                "competitor_delta": int(r["pdfcore_vs_pdfelement_bytes"] or 0),
                "history_best_delta": int(r["history_best_delta"] or 0),
                "history_latest_delta": int(r["history_latest_delta"] or 0),
            },
        })
    return rows


def metric_chart_rows(db: Database, file_result_id: int) -> list[dict]:
    out = []
    for r in db.metrics_for_file(file_result_id):
        role = r["role"]
        estimated = _loads(r["estimated_categories_json"], {})
        object_categories = _loads(r["object_categories_json"], {})
        filters = _loads(r["filters_json"], {})
        risk_flags = _loads(r["risk_flags_json"], [])
        per_page_metrics = _loads(r["per_page_metrics_json"], [])

        base_metrics = {
            "size_bytes": int(r["size_bytes"] or 0),
            "page_count": int(r["page_count"] or 0),
            "object_count": int(r["object_count"] or 0),
            "stream_count": int(r["stream_count"] or 0),
            "image_count": int(r["image_count"] or 0),
            "font_count": int(r["font_count"] or 0),
            "xobject_count": int(r["xobject_count"] or 0),
            "metadata_count": int(r["metadata_count"] or 0),
            "content_stream_count": int(r["content_stream_count"] or 0),
            "resource_dict_count": int(r["resource_dict_count"] or 0),
            "annotation_count": int(r["annotation_count"] or 0),
            "form_xobject_count": int(r["form_xobject_count"] or 0),
            "image_xobject_count": int(r["image_xobject_count"] or 0),
            "objstm_count": int(r["objstm_count"] or 0),
            "xref_count": int(r["xref_count"] or 0),
            "trailer_count": int(r["trailer_count"] or 0),
            "is_linearized": int(r["is_linearized"] or 0),
            "is_encrypted": int(r["is_encrypted"] or 0),
            "stream_raw_bytes_total": int(r["stream_raw_bytes_total"] or 0),
            "declared_stream_length_total": int(r["declared_stream_length_total"] or 0),
            "estimated_uncompressed_stream_bytes": int(r["estimated_uncompressed_stream_bytes"] or 0),
            "duplicate_stream_groups": int(r["duplicate_stream_groups"] or 0),
            "duplicate_stream_waste_bytes": int(r["duplicate_stream_waste_bytes"] or 0),
            "risk_flags": risk_flags,
            "per_page_metrics": per_page_metrics,
        }

        out.append({
            "role": role,
            "title": f"{role}：结构体积估算",
            "subtitle": "按资源/对象特征估算体积分布",
            "slices": _dict_to_slices(estimated),
            "metrics": base_metrics,
        })
        out.append({
            "role": role,
            "title": f"{role}：对象分类分布",
            "subtitle": "按 PDF 间接对象类型统计数量",
            "slices": _dict_to_slices(object_categories),
            "metrics": base_metrics,
        })
        out.append({
            "role": role,
            "title": f"{role}：Stream Filter 分布",
            "subtitle": "按 /Filter 出现次数统计",
            "slices": _dict_to_slices(filters),
            "metrics": base_metrics,
        })
        out.append({
            "role": role,
            "title": f"{role}：结构计数概览",
            "subtitle": "页面、对象、流、图片、字体等核心结构数量",
            "slices": [
                {"label": "页面", "value": base_metrics["page_count"]},
                {"label": "间接对象", "value": base_metrics["object_count"]},
                {"label": "流对象", "value": base_metrics["stream_count"]},
                {"label": "图片", "value": base_metrics["image_count"]},
                {"label": "字体", "value": base_metrics["font_count"]},
                {"label": "XObject", "value": base_metrics["xobject_count"]},
                {"label": "注释/交互", "value": base_metrics["annotation_count"]},
            ],
            "metrics": base_metrics,
        })
    return out


def structural_delta_rows(db: Database, file_result_id: int) -> list[dict]:
    """全指标结构对比：覆盖 document_metrics 表中所有可用字段。"""
    metrics = {row["role"]: row for row in db.metrics_for_file(file_result_id)}
    source = metrics.get("原始PDF")
    core = metrics.get("PDFCore")
    competitor = metrics.get("PDFelement")
    rows = []
    if source and core:
        rows.append(_delta_row("PDFCore vs 原始PDF", core, source))
    if competitor and core:
        rows.append(_delta_row("PDFCore vs PDFelement", core, competitor))
    return rows


def _delta_row(title: str, left, base) -> dict:
    """对比两个文档版本的所有可用指标，输出差异。"""
    # 按主题分组：体积、页面结构、对象类型、流、额外结构
    key_groups = [
        ("📦 体积", [
            ("文件大小", "size_bytes"),
        ]),
        ("📄 页面", [
            ("页面", "page_count"),
            ("页面树", "page_tree_count"),
            ("Catalog", "catalog_count"),
            ("大纲", "outline_count"),
        ]),
        ("🧩 对象", [
            ("间接对象", "object_count"),
            ("对象流(ObjStm)", "objstm_count"),
            ("资源字典", "resource_dict_count"),
        ]),
        ("🖼 资源", [
            ("图片XObject", "image_xobject_count"),
            ("图片标记", "image_count"),
            ("字体对象", "font_count"),
            ("字体描述符", "font_descriptor_count"),
            ("XObject", "xobject_count"),
            ("Form XObject", "form_xobject_count"),
            ("元数据", "metadata_count"),
        ]),
        ("📝 内容", [
            ("内容流", "content_stream_count"),
            ("注释/交互", "annotation_count"),
            ("嵌入文件", "embedded_file_count"),
        ]),
        ("🌊 流数据", [
            ("流对象", "stream_count"),
            ("流原始字节", "stream_raw_bytes_total"),
            ("声明流长度", "declared_stream_length_total"),
            ("估算解压字节", "estimated_uncompressed_stream_bytes"),
        ]),
        ("♻ 重复", [
            ("重复流组", "duplicate_stream_groups"),
            ("重复流浪费", "duplicate_stream_waste_bytes"),
        ]),
        ("🔗 引用", [
            ("xref段落", "xref_count"),
            ("trailer", "trailer_count"),
        ]),
        ("🔒 属性", [
            ("线性化", "is_linearized"),
            ("加密", "is_encrypted"),
        ]),
    ]

    slices = []
    details = []
    for group_name, keys in key_groups:
        group_details = []
        for label, key in keys:
            diff = int(left[key] or 0) - int(base[key] or 0)
            if diff != 0:
                slices.append({"label": label, "value": abs(diff)})
                group_details.append(f"{label}: {diff:+}")
        if group_details:
            details.append(f"【{group_name}】")
            details.extend(group_details)

    return {
        "title": title,
        "subtitle": f"共 {len(slices)} 项差异，覆盖 {len(key_groups)} 个维度",
        "slices": slices,
        "details": details,
    }


def resource_category_comparison_rows(db: Database, file_result_id: int) -> list[dict]:
    """对象分类对比：比较两个版本的 object_categories_json 分布差异。"""
    metrics = {row["role"]: row for row in db.metrics_for_file(file_result_id)}
    source = metrics.get("原始PDF")
    core = metrics.get("PDFCore")
    competitor = metrics.get("PDFelement")
    rows = []

    def _cat_delta(left, base, title):
        left_cats = _loads(left["object_categories_json"], {}) if left else {}
        base_cats = _loads(base["object_categories_json"], {}) if base else {}
        if not left_cats and not base_cats:
            return None

        all_keys = set(left_cats.keys()) | set(base_cats.keys())
        slices = []
        details = []
        for k in sorted(all_keys, key=lambda x: abs(int(left_cats.get(x, 0)) - int(base_cats.get(x, 0))), reverse=True):
            lv = int(left_cats.get(k, 0))
            bv = int(base_cats.get(k, 0))
            diff = lv - bv
            if diff != 0:
                slices.append({"label": k, "value": abs(diff)})
                details.append(f"{k}: {bv}→{lv} ({diff:+d})")
        if not slices:
            return None
        return {
            "title": title,
            "subtitle": f"共 {len(slices)} 类对象发生变化",
            "slices": slices,
            "details": details,
        }

    if core and source:
        result = _cat_delta(core, source, "PDFCore vs 原始PDF — 对象分类分布变化")
        if result:
            rows.append(result)
    if competitor and core:
        result = _cat_delta(core, competitor, "PDFCore vs PDFelement — 对象分类分布变化")
        if result:
            rows.append(result)
    return rows


def _loads(value: str, default):
    try:
        return json.loads(value or "")
    except Exception:
        return default


def _dict_to_slices(value: dict) -> list[dict]:
    return [{"label": str(k), "value": int(v or 0)} for k, v in sorted(value.items(), key=lambda item: int(item[1] or 0), reverse=True) if int(v or 0) > 0]


def per_page_comparison_rows(db: Database, file_result_id: int) -> list[dict]:
    """返回页面级对象对比数据：分析 PDFCore vs 原始 / PDFelement 在每页的对象差异。"""
    metrics = {row["role"]: row for row in db.metrics_for_file(file_result_id)}
    source = metrics.get("原始PDF")
    core = metrics.get("PDFCore")
    competitor = metrics.get("PDFelement")
    rows = []

    def _page_deltas(left, base, title):
        left_pages = _loads(left["per_page_metrics_json"], []) if left else []
        base_pages = _loads(base["per_page_metrics_json"], []) if base else []
        if not left_pages or not base_pages:
            return None
        # 找出对象差距最大的页面
        deltas = []
        max_idx = max(len(left_pages), len(base_pages))
        for i in range(max_idx):
            lp = left_pages[i] if i < len(left_pages) else {}
            bp = base_pages[i] if i < len(base_pages) else {}
            diff_fonts = lp.get("fonts", 0) - bp.get("fonts", 0)
            diff_images = lp.get("images", 0) - bp.get("images", 0)
            diff_xobjects = lp.get("xobjects", 0) - bp.get("xobjects", 0)
            diff_streams = lp.get("content_streams", 0) - bp.get("content_streams", 0)
            total_diff = abs(diff_fonts) + abs(diff_images) + abs(diff_xobjects) + abs(diff_streams)
            deltas.append({
                "page": i + 1,
                "diff_total": total_diff,
                "fonts": diff_fonts,
                "images": diff_images,
                "xobjects": diff_xobjects,
                "streams": diff_streams,
            })
        # 按差异总量排序
        deltas.sort(key=lambda d: d["diff_total"], reverse=True)
        top = deltas[:5]  # 前5个差异最大的页面
        slices = []
        details = []
        for d in top:
            label = f"第{d['page']}页"
            slices.append({"label": label, "value": max(1, d["diff_total"])})
            parts = []
            if d["fonts"] != 0:
                parts.append(f"字体{d['fonts']:+d}")
            if d["images"] != 0:
                parts.append(f"图片{d['images']:+d}")
            if d["xobjects"] != 0:
                parts.append(f"XObject{d['xobjects']:+d}")
            if d["streams"] != 0:
                parts.append(f"内容流{d['streams']:+d}")
            details.append(f"第{d['page']}页: {' '.join(parts)}" if parts else f"第{d['page']}页: 无差异")
        return {"title": title, "subtitle": "差异最大的前5页（按对象变化总量排序）",
                "slices": slices, "details": details[:5]}

    if core and source:
        result = _page_deltas(core, source, "PDFCore vs 原始PDF - 页面对象差异")
        if result:
            rows.append(result)
    if competitor and core:
        result = _page_deltas(core, competitor, "PDFCore vs PDFelement - 页面对象差异")
        if result:
            rows.append(result)
    return rows


def deep_page_comparison_data(db: Database, file_result_id: int) -> dict:
    """
    深度对比数据：返回完整的页面级和资源级对比数据（字节级）。
    
    资源类别(12种): fonts/字体, images/图片, xobjects/XObject,
    form_xobjects/FormXObject, content_streams/内容流, metadata/元数据,
    annotations/注释, objstm/对象流, resource_dict/资源字典,
    font_descriptor/字体描述符, embedded_file/嵌入文件, other/其他
    
    返回结构:
    {
        "vs_original": {
            "page_deltas": [{page, total_bytes, font_bytes, image_bytes, ...}],
            "resource_ranking": [{resource, category, total_diff, contribution_pct}],
            "net_change": {font_bytes, image_bytes, ...},
            "total_pages": N,
        },
        "vs_competitor": { ... }
    }
    """
    metrics = {row["role"]: row for row in db.metrics_for_file(file_result_id)}
    source = metrics.get("原始PDF")
    core = metrics.get("PDFCore")
    competitor = metrics.get("PDFelement")

    # 所有资源类型定义：(显示名, 字节字段, 对象计数字段)
    RESOURCE_TYPES = [
        ("字体",              "font_bytes",  "fonts"),
        ("图片",              "image_bytes", "images"),
        ("XObject",           "xobj_bytes",  "xobjects"),
        ("Form XObject",      "xobj_bytes",  "form_xobjects"),
        ("内容流",            "stream_bytes", "content_streams"),
        ("元数据",            "meta_bytes",  "metadata"),
        ("注释/交互",         "annot_bytes", "annotations"),
        ("对象流",            "objstm_bytes","objstm"),
        ("资源字典",          "other_bytes", "resource_dict"),
        ("字体描述符",        "other_bytes", "font_descriptor"),
        ("嵌入文件",          "other_bytes", "embedded_file"),
        ("其他",              "other_bytes", "other"),
    ]

    def _compute(left, base):
        left_pages = _loads(left["per_page_metrics_json"], []) if left else []
        base_pages = _loads(base["per_page_metrics_json"], []) if base else []
        if not left_pages or not base_pages:
            return None

        # 逐页计算字节差异
        page_deltas = []
        max_idx = max(len(left_pages), len(base_pages))
        for i in range(max_idx):
            lp = left_pages[i] if i < len(left_pages) else {}
            bp = base_pages[i] if i < len(base_pages) else {}
            entry = {"page": i + 1}
            total_bytes = 0
            for label, byte_key, obj_key in RESOURCE_TYPES:
                lv = lp.get(byte_key, 0) or 0
                bv = bp.get(byte_key, 0) or 0
                diff = lv - bv
                abs_diff = abs(diff)
                entry[byte_key] = diff
                entry[f"{obj_key}_count"] = (lp.get(obj_key, 0) or 0) - (bp.get(obj_key, 0) or 0)
                total_bytes += abs_diff
            entry["total_bytes"] = total_bytes
            page_deltas.append(entry)

        # 页面按总字节差异降序排列
        page_deltas.sort(key=lambda d: d["total_bytes"], reverse=True)

        # 资源贡献度排名（按字节差异绝对值汇总）
        resource_agg = {}
        for label, byte_key, obj_key in RESOURCE_TYPES:
            total_abs_diff = sum(abs(d[byte_key]) for d in page_deltas)
            if total_abs_diff > 0:
                cat = label.split("/")[0]
                resource_agg[cat] = resource_agg.get(cat, 0) + total_abs_diff
        total_all = sum(resource_agg.values()) or 1
        resource_ranking = sorted(
            [{"resource": k, "total_diff": v, "contribution_pct": round(v / total_all * 100, 1)}
             for k, v in resource_agg.items()],
            key=lambda x: x["total_diff"], reverse=True
        )

        # 净变化量
        net_change = {}
        for label, byte_key, obj_key in RESOURCE_TYPES:
            cat = label.split("/")[0]
            net_sum = sum(d[byte_key] for d in page_deltas)
            if net_sum not in net_change:
                net_change[cat] = net_sum
            elif abs(net_sum) > abs(net_change[cat]):
                net_change[cat] = net_sum

        return {
            "page_deltas": page_deltas,
            "resource_ranking": resource_ranking,
            "net_change": net_change,
            "total_pages": max_idx,
        }

    result = {}
    if core and source:
        result["vs_original"] = _compute(core, source)
    if competitor and core:
        result["vs_competitor"] = _compute(core, competitor)
    return result
