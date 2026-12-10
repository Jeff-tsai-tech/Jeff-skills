"""
Commercial-grade 8-bit RGB RLE-compressed layered PSD exporter & roundtrip verifier.

Usage:
  python export_psd.py --dir <parts_dir> [--out model-HD.psd] [--orig <original.png>] [--tree <psd_tree.json>]

Optional --tree JSON format (bottom-to-top, matching rig.json zIndex order strictly):
  [
    {"type": "group", "name": "02_身体与服饰", "ascii": "02_body", "children": [
      {"type": "part", "id": "torso_body"},
      {"type": "group", "name": "子组", "ascii": "sub", "children": [{"type": "part", "id": "..."}]}
    ]}
  ]
If --tree is omitted, contiguous zIndex runs of the same `group` in rig.json are grouped automatically.
"""

import os
import json
import argparse
import numpy as np
from PIL import Image
from psd_tools import PSDImage
from psd_tools.psd import PSD, FileHeader, ColorModeData, ImageResources, LayerAndMaskInformation, ImageData, base
from psd_tools.psd.layer_and_mask import (
    LayerInfo, LayerRecords, LayerRecord,
    ChannelInfo, ChannelImageData, ChannelDataList, ChannelData,
    LayerFlags, LayerBlendingRanges,
)
from psd_tools.psd.tagged_blocks import TaggedBlocks, TaggedBlock, SectionDividerSetting
from psd_tools.psd.image_resources import ImageResource, ResoulutionInfo
from psd_tools.constants import ColorMode, Compression, ChannelID, BlendMode, Tag, SectionDivider, Resource

GROUP_ZH = {
    'hair': '头发与兽耳',
    'accessory': '飘带与配饰',
    'cloth': '服饰与鞋履',
    'body': '身体与四肢',
    'hand': '手掌与逐指',
    'face': '五官与表情',
}


def auto_build_tree(parts_sorted):
    """Group contiguous zIndex runs by part['group'] so compositing order matches rig.json 100%."""
    runs = []
    for p in parts_sorted:
        g = p.get('group', 'misc')
        if not runs or runs[-1][0] != g:
            runs.append([g, [p['id']]])
        else:
            runs[-1][1].append(p['id'])
    total = len(runs)
    nodes = []
    for idx, (g, pids) in enumerate(runs):
        num = total - idx
        name_zh = f'{num:02d}_{GROUP_ZH.get(g, g)}'
        ascii_name = f'{num:02d}_{g}'
        nodes.append(('group', name_zh, ascii_name, [('part', pid) for pid in pids]))
    return nodes


def parse_json_tree(items):
    nodes = []
    for it in items:
        t = it.get('type')
        if t == 'part':
            nodes.append(('part', it['id']))
        elif t == 'group':
            nodes.append(('group', it['name'], it.get('ascii', it['name']), parse_json_tree(it['children'])))
        else:
            raise ValueError(f'Unknown tree node type: {t}')
    return nodes


def collect_part_ids(nodes):
    out = []
    for n in nodes:
        if n[0] == 'part':
            out.append(n[1])
        elif n[0] == 'group':
            out.extend(collect_part_ids(n[3]))
    return out


def count_groups(nodes):
    c = 0
    for n in nodes:
        if n[0] == 'group':
            c += 1 + count_groups(n[3])
    return c


def make_empty_channels():
    cis = [
        ChannelInfo(id=cid, length=2)
        for cid in (ChannelID.TRANSPARENCY_MASK, ChannelID.CHANNEL_0, ChannelID.CHANNEL_1, ChannelID.CHANNEL_2)
    ]
    cds = ChannelDataList([ChannelData(compression=Compression.RAW, data=b'') for _ in range(4)])
    return cis, cds


def make_group_divider(lyid):
    cis, cds = make_empty_channels()
    tb = TaggedBlocks([
        (Tag.SECTION_DIVIDER_SETTING, TaggedBlock(key=Tag.SECTION_DIVIDER_SETTING, data=SectionDividerSetting(kind=SectionDivider.BOUNDING_SECTION_DIVIDER))),
        (Tag.UNICODE_LAYER_NAME, TaggedBlock(key=Tag.UNICODE_LAYER_NAME, data=base.StringElement('</Layer group>'))),
        (Tag.LAYER_ID, TaggedBlock(key=Tag.LAYER_ID, data=base.IntegerElement(lyid))),
    ])
    rec = LayerRecord(
        top=0, left=0, bottom=0, right=0,
        channel_info=cis, blend_mode=BlendMode.NORMAL, opacity=255,
        flags=LayerFlags(visible=True, pixel_data_irrelevant=True),
        blending_ranges=LayerBlendingRanges(), name='</Layer group>', tagged_blocks=tb,
    )
    return rec, cds


def make_group_start(name_uni, ascii_name, lyid):
    cis, cds = make_empty_channels()
    tb = TaggedBlocks([
        (Tag.SECTION_DIVIDER_SETTING, TaggedBlock(
            key=Tag.SECTION_DIVIDER_SETTING,
            data=SectionDividerSetting(kind=SectionDivider.OPEN_FOLDER, signature=b'8BIM', blend_mode=BlendMode.PASS_THROUGH),
        )),
        (Tag.UNICODE_LAYER_NAME, TaggedBlock(key=Tag.UNICODE_LAYER_NAME, data=base.StringElement(name_uni))),
        (Tag.LAYER_ID, TaggedBlock(key=Tag.LAYER_ID, data=base.IntegerElement(lyid))),
    ])
    rec = LayerRecord(
        top=0, left=0, bottom=0, right=0,
        channel_info=cis, blend_mode=BlendMode.PASS_THROUGH, opacity=255,
        flags=LayerFlags(visible=True, pixel_data_irrelevant=True),
        blending_ranges=LayerBlendingRanges(), name=ascii_name.encode('ascii', 'replace').decode('ascii')[:255], tagged_blocks=tb,
    )
    return rec, cds


def make_pixel_layer(rgba, x0, y0, name_uni, ascii_name, visible, lyid):
    h, w, _ = rgba.shape
    cids = (ChannelID.TRANSPARENCY_MASK, ChannelID.CHANNEL_0, ChannelID.CHANNEL_1, ChannelID.CHANNEL_2)
    arr_idx = (3, 0, 1, 2)
    cis, cds = [], []
    for cid, ai in zip(cids, arr_idx):
        cd = ChannelData(compression=Compression.RLE)
        n = cd.set_data(rgba[..., ai].tobytes(), w, h, 8, version=1)
        cds.append(cd)
        cis.append(ChannelInfo(id=cid, length=2 + n))
    tb = TaggedBlocks([
        (Tag.UNICODE_LAYER_NAME, TaggedBlock(key=Tag.UNICODE_LAYER_NAME, data=base.StringElement(name_uni))),
        (Tag.LAYER_ID, TaggedBlock(key=Tag.LAYER_ID, data=base.IntegerElement(lyid))),
    ])
    rec = LayerRecord(
        top=y0, left=x0, bottom=y0 + h, right=x0 + w,
        channel_info=cis, blend_mode=BlendMode.NORMAL, opacity=255,
        flags=LayerFlags(visible=visible),
        blending_ranges=LayerBlendingRanges(), name=ascii_name.encode('ascii', 'replace').decode('ascii')[:255], tagged_blocks=tb,
    )
    return rec, ChannelDataList(cds)


def export_and_validate_psd(out_dir, psd_name='model-HD.psd', orig_ref_path=None, tree_json_path=None, update_rig=True):
    out_dir = os.path.abspath(out_dir)
    rig_path = os.path.join(out_dir, 'rig.json')
    psd_path = os.path.join(out_dir, psd_name) if not os.path.isabs(psd_name) else psd_name
    orig_path = orig_ref_path or os.path.join(out_dir, 'reference', 'original.png')

    with open(rig_path, 'r', encoding='utf-8') as f:
        rig = json.load(f)

    W, H = int(rig['canvasWidth']), int(rig['canvasHeight'])
    parts_sorted = sorted(rig['parts'], key=lambda x: x['zIndex'])
    expected_ids = [p['id'] for p in parts_sorted]
    parts_by_id = {p['id']: p for p in parts_sorted}

    if tree_json_path:
        with open(tree_json_path, 'r', encoding='utf-8') as f:
            tree_nodes = parse_json_tree(json.load(f))
    else:
        tree_nodes = auto_build_tree(parts_sorted)

    tree_ids = collect_part_ids(tree_nodes)
    assert tree_ids == expected_ids, 'PSD tree part order does not match rig.json zIndex!'

    full_tree = []
    has_ref = os.path.exists(orig_path)
    if has_ref:
        full_tree.append(('layer', '__ref_original__', f'[参考·关闭] 原图 {W}×{H} 对照', False))
    full_tree.extend(tree_nodes)

    recs, cdlist = [], []
    lyid_counter = 100
    merged_comp = np.zeros((H, W, 4), dtype=np.float32)

    def emit_nodes(nodes):
        nonlocal lyid_counter
        for node in nodes:
            kind = node[0]
            if kind == 'layer':
                _, _, name_uni, vis = node
                ref_im = Image.open(orig_path).convert('RGBA')
                if ref_im.size != (W, H):
                    ref_im = ref_im.resize((W, H), Image.Resampling.LANCZOS)
                ref_rgba = np.array(ref_im, dtype=np.uint8)
                lyid_counter += 1
                r, c = make_pixel_layer(ref_rgba, 0, 0, name_uni, 'reference_original', vis, lyid_counter)
                recs.append(r); cdlist.append(c)
            elif kind == 'part':
                pid = node[1]
                p = parts_by_id[pid]
                b = p['bounds']
                x0, y0, cw, ch = int(b['x']), int(b['y']), int(b['w']), int(b['h'])
                rgba = np.array(Image.open(os.path.join(out_dir, p['src'])).convert('RGBA'), dtype=np.uint8)
                assert rgba.shape[:2] == (ch, cw), f'{pid} shape mismatch {rgba.shape} vs {(ch, cw)}'
                lyid_counter += 1
                name_uni = f"{p.get('nameZh', p.get('name', pid))} [{pid}]"
                r, c = make_pixel_layer(rgba, x0, y0, name_uni, pid, bool(p.get('visible', True)), lyid_counter)
                recs.append(r); cdlist.append(c)
                if p.get('visible', True):
                    im_f = rgba.astype(np.float32)
                    sa = im_f[..., 3:4] / 255.0
                    da = merged_comp[y0:y0 + ch, x0:x0 + cw, 3:4] / 255.0
                    out_a = sa + da * (1.0 - sa)
                    safe_a = np.maximum(out_a, 1e-5)
                    out_rgb = (im_f[..., :3] * sa + merged_comp[y0:y0 + ch, x0:x0 + cw, :3] * da * (1.0 - sa)) / safe_a
                    merged_comp[y0:y0 + ch, x0:x0 + cw, :3] = np.where(out_a > 1e-4, out_rgb, merged_comp[y0:y0 + ch, x0:x0 + cw, :3])
                    merged_comp[y0:y0 + ch, x0:x0 + cw, 3:4] = out_a * 255.0
            elif kind == 'group':
                _, name_uni, ascii_name, children = node
                lyid_counter += 1
                r_div, c_div = make_group_divider(lyid_counter)
                recs.append(r_div); cdlist.append(c_div)
                emit_nodes(children)
                lyid_counter += 1
                r_grp, c_grp = make_group_start(name_uni, ascii_name, lyid_counter)
                recs.append(r_grp); cdlist.append(c_grp)

    print(f'Packing {len(expected_ids)} layers (+{int(has_ref)} ref) into {psd_path}...')
    emit_nodes(full_tree)

    header = FileHeader(channels=4, height=H, width=W, depth=8, color_mode=ColorMode.RGB)
    res = ImageResources.new()
    res[Resource.RESOLUTION_INFO] = ImageResource(
        key=Resource.RESOLUTION_INFO,
        data=ResoulutionInfo(
            horizontal=300 << 16, horizontal_unit=1, width_unit=1,
            vertical=300 << 16, vertical_unit=1, height_unit=1,
        ),
    )

    # Adobe PSD spec: composite merged ImageData over white background
    af_m = merged_comp[..., 3:4] / 255.0
    merged_white_rgb = np.clip(merged_comp[..., :3] * af_m + 255.0 * (1.0 - af_m), 0, 255).astype(np.uint8)
    merged_a_u8 = np.clip(merged_comp[..., 3], 0, 255).astype(np.uint8)
    img_data = ImageData(compression=Compression.RLE)
    img_data.set_data([
        merged_white_rgb[..., 0].tobytes(),
        merged_white_rgb[..., 1].tobytes(),
        merged_white_rgb[..., 2].tobytes(),
        merged_a_u8.tobytes(),
    ], header)

    psd_obj = PSD(
        header=header,
        color_mode_data=ColorModeData(),
        image_resources=res,
        layer_and_mask_information=LayerAndMaskInformation(
            layer_info=LayerInfo(
                layer_count=-len(recs),
                layer_records=LayerRecords(recs),
                channel_image_data=ChannelImageData(cdlist),
            )
        ),
        image_data=img_data,
    )

    with open(psd_path, 'wb') as fp:
        psd_obj.write(fp)

    size_mb = round(os.path.getsize(psd_path) / (1024 * 1024), 2)
    print(f'Wrote {psd_path} ({size_mb} MB)')

    # Independent psd_tools roundtrip validation
    psd_opened = PSDImage.open(psd_path)
    assert psd_opened.size == (W, H), f'Size mismatch {psd_opened.size}'
    assert psd_opened.depth == 8, f'Depth mismatch {psd_opened.depth}'

    pixel_layers = [l for l in psd_opened.descendants() if not l.is_group()]
    groups = [l for l in psd_opened.descendants() if l.is_group()]
    exp_groups = count_groups(tree_nodes)
    exp_layers = len(expected_ids) + int(has_ref)
    print(f'PSD verified: {len(groups)} groups, {len(pixel_layers)} pixel layers')
    assert len(groups) == exp_groups, f'Expected {exp_groups} groups, got {len(groups)}'
    assert len(pixel_layers) == exp_layers, f'Expected {exp_layers} pixel layers, got {len(pixel_layers)}'

    max_layer_err = 0
    for l in pixel_layers:
        if '[参考·关闭]' in l.name:
            assert not l.visible, 'Reference layer must be hidden!'
            continue
        pid = l.name.split('[')[-1].rstrip(']')
        assert l.visible == bool(parts_by_id[pid].get('visible', True)), f'Visibility mismatch on {pid}'
        disk_im = np.array(Image.open(os.path.join(out_dir, parts_by_id[pid]['src'])).convert('RGBA'))
        psd_im = np.array(l.topil())
        err = int(np.abs(disk_im.astype(np.int32) - psd_im.astype(np.int32)).max())
        if err > max_layer_err:
            max_layer_err = err
    print(f'Max per-layer pixel error across {len(expected_ids)} layers = {max_layer_err}')
    assert max_layer_err == 0, f'Layer roundtrip mismatch: {max_layer_err}'

    psd_comp = np.array(psd_opened.composite(), dtype=np.float32)
    mask = merged_comp[..., 3] > 20.0
    comp_mae = float(np.abs(psd_comp[mask, :3] - merged_comp[mask, :3]).mean())
    print(f'PSD composite() vs Python assembled RGB MAE = {comp_mae:.4f}')
    assert comp_mae < 1.0, f'PSD composite mismatch: MAE={comp_mae}'

    if update_rig:
        rig['psdFile'] = f'./{os.path.basename(psd_path)}'
        rig['psdSizeMB'] = size_mb
        with open(rig_path, 'w', encoding='utf-8') as f:
            json.dump(rig, f, ensure_ascii=False, indent=2)
    print('PSD validation PASSED!')
    return {'psd_path': psd_path, 'size_mb': size_mb, 'groups': len(groups), 'layers': len(pixel_layers), 'comp_mae': comp_mae}


def main():
    ap = argparse.ArgumentParser(description='Export & validate commercial 8-bit RGB RLE PSD from rig.json')
    ap.add_argument('--dir', required=True, help='Directory containing rig.json and parts/')
    ap.add_argument('--out', default='model-HD.psd', help='Output PSD filename (inside --dir if relative)')
    ap.add_argument('--orig', default=None, help='Optional path to native original PNG for bottom reference layer')
    ap.add_argument('--tree', default=None, help='Optional JSON file defining custom nested PSD folder hierarchy')
    ap.add_argument('--no-update-rig', action='store_true', help='Do not write psdFile/psdSizeMB back to rig.json')
    args = ap.parse_args()
    export_and_validate_psd(args.dir, args.out, args.orig, args.tree, update_rig=not args.no_update_rig)


if __name__ == '__main__':
    main()
