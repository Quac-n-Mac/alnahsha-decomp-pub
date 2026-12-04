#!/usr/bin/env python3
"""Boy home clips export. Usage: boy_clips_export.py <Data dir> <out dir>"""
import UnityPy, struct, json, sys, os
D = sys.argv[1]; OUT = sys.argv[2]; os.makedirs(OUT, exist_ok=True)
env = UnityPy.load(D + '/data.unity3d', D + '/sharedassets0.resource')
byid = {}
for o in env.objects: byid[(o.assets_file.name, o.path_id)] = o
P = lambda o: o.parse_as_object()
SA2 = 'sharedassets2.assets'; L2 = 'level2'
def goname(o):
    try: return P(o).m_Name
    except Exception: return '?'
def comps(o):
    return [byid.get((o.assets_file.name, c.path_id)) for c in P(o).m_Components]
def tfm(o):
    for c in comps(o):
        if c is not None and c.type.name in ('Transform', 'RectTransform'): return c
def path(o):
    t = tfm(o); fn = o.assets_file.name; n = []
    while t is not None:
        tt = P(t); n.append(goname(byid[(fn, tt.m_GameObject.path_id)]))
        f = tt.m_Father.path_id; t = byid.get((fn, f)) if f else None
    return '/'.join(reversed(n))
def loc(o):
    t = P(tfm(o))
    return {'pos': [round(v, 5) for v in (t.m_LocalPosition.x, t.m_LocalPosition.y, t.m_LocalPosition.z)],
            'quat_xyzw': [round(v, 5) for v in (t.m_LocalRotation.x, t.m_LocalRotation.y, t.m_LocalRotation.z, t.m_LocalRotation.w)],
            'scale': [round(v, 5) for v in (t.m_LocalScale.x, t.m_LocalScale.y, t.m_LocalScale.z)]}
def active_eff(o):
    fn = o.assets_file.name
    if not P(o).m_IsActive: return False
    t = P(tfm(o)).m_Father
    while t.path_id:
        tr = byid[(fn, t.path_id)]; g = byid[(fn, P(tr).m_GameObject.path_id)]
        if not P(g).m_IsActive: return False
        t = P(tr).m_Father
    return True
md = [o for o in env.objects if o.assets_file.name == SA2 and o.type.name == 'GameObject' and path(o) == 'Player/Mesh_Data'][0]
rel = []
def rec(g, p):
    for c in P(tfm(g)).m_Children:
        cg = byid[(SA2, P(byid[(SA2, c.path_id)]).m_GameObject.path_id)]
        q = (p + '/' + goname(cg)) if p else goname(cg); rel.append(q); rec(cg, q)
rec(md, '')
idx = {}
for i, p in enumerate(rel): idx.setdefault(p, i)   # first occurrence for duplicate sibling names
dups = sorted({p for p in rel if rel.count(p) > 1})
def clip(name):
    return [o for o in env.objects if o.assets_file.name == SA2 and o.type.name == 'AnimationClip' and P(o).m_Name == name][0]
def keyl(c, n):
    out = []
    for k in c.curve.m_Curve:
        v = k.value; out.append([round(k.time, 6)] + [round(getattr(v, a), 6) for a in 'xyzw'[:n]])
    return out
res = {'clips': {}, 'nodes': rel, 'duplicate_node_paths(index is first match)': dups, 'unmapped_curves': {}}
for name in ('ANIM_Azuz_mainMenuidle', 'ANIM_Azuz_mainMenuKurta', 'New_celebration'):
    d = P(clip(name)); mx = 0
    r, t, s, unm = [], [], [], []
    for kind, n, dst in (('m_RotationCurves', 4, r), ('m_PositionCurves', 3, t), ('m_ScaleCurves', 3, s)):
        for cv in getattr(d, kind):
            ks = keyl(cv, n)
            if ks: mx = max(mx, ks[-1][0])
            if cv.path in idx: dst.append([idx[cv.path], ks])
            else: unm.append({'kind': kind[2:5], 'path': cv.path, 'keys': ks})
    res['clips'][name] = {'d': round(mx, 6), 'loop': d.m_WrapMode in (2, 4), 'wrap_mode': d.m_WrapMode, 'sample_rate': d.m_SampleRate,
        'r': r, 't': t, 's': s, 'events': [{'t': round(e.time, 5), 'fn': e.functionName} for e in d.m_Events],
        'float_curves': [{'path': f.path, 'attr': f.attribute, 'keys': [[round(k.time, 5), round(k.value, 5)] for k in f.curve.m_Curve]} for f in d.m_FloatCurves],
        'curve_counts': {'r': len(r), 't': len(t), 's': len(s), 'unmapped': len(unm)}}
    res['unmapped_curves'][name] = unm
# phones
ph = {'prefab_sharedassets2_Player': [], 'level2_scene': []}
for o in env.objects:
    if o.type.name == 'GameObject' and goname(o) in ('phone', 'boy_phone', 'Boy_phone_new_2'):
        p = path(o)
        if o.assets_file.name == SA2 and p.startswith('Player/'): ph['prefab_sharedassets2_Player'].append(dict(path=p, **loc(o), self_active=P(o).m_IsActive, effective_active=active_eff(o)))
        if o.assets_file.name == L2: ph['level2_scene'].append(dict(path=p, **loc(o), self_active=P(o).m_IsActive, effective_active=active_eff(o)))
res['phone'] = ph
# renderers at home (prefab defaults)
rend = []
for o in env.objects:
    if o.assets_file.name == SA2 and o.type.name == 'GameObject':
        cn = [c.type.name for c in comps(o) if c is not None]
        if any(c in ('SkinnedMeshRenderer', 'MeshRenderer') for c in cn):
            p = path(o)
            if p.startswith('Player/Mesh_Data/'):
                en = None
                for c in comps(o):
                    if c is not None and c.type.name in ('SkinnedMeshRenderer', 'MeshRenderer'): en = P(c).m_Enabled
                rend.append({'path': p.replace('Player/Mesh_Data/', ''), 'go_self_active': P(o).m_IsActive, 'effective_active': active_eff(o), 'renderer_enabled': en})
res['renderers_prefab_defaults'] = rend
# level2 preview characters
pv = []
for o in env.objects:
    if o.assets_file.name == L2 and o.type.name == 'GameObject':
        p = path(o)
        if 'PreviewCharacter/' in p and p.count('/') == [x for x in [p.split('PreviewCharacter/')[0].count('/') + 2]][0] and True:
            pv.append({'path': p, 'active': P(o).m_IsActive})
res['level2_preview_character_roots'] = pv
json.dump(res, open(OUT + '/alnahsha_boy_home_clips.json', 'w'), separators=(',', ':'))
print('ok', os.path.getsize(OUT + '/alnahsha_boy_home_clips.json'), {k: v['curve_counts'] for k, v in res['clips'].items()}, 'dups', len(dups))
