#!/usr/bin/env python3
"""Scene/audio/home export from a Unity APK data dir. Usage: apk_scene_export.py <Data dir> <out dir>"""
import UnityPy, struct, json, re, sys, os, collections
D = sys.argv[1]; OUT = sys.argv[2]; os.makedirs(OUT, exist_ok=True)
env = UnityPy.load(D + '/data.unity3d', D + '/sharedassets0.resource')
byid = {}; FILES = {}
for o in env.objects:
    byid[(o.assets_file.name, o.path_id)] = o; FILES[o.assets_file.name] = o.assets_file
notes = []
def extname(fn, fid):
    if fid == 0: return fn
    p = FILES[fn].externals[fid - 1]
    return (getattr(p, 'path', None) or str(p)).split('/')[-1].replace('archive:', '')
def ref(fn, fid, pid):
    return byid.get((extname(fn, fid), pid)) if pid else None
def P(o): return o.parse_as_object()
def comps(o):
    fn = o.assets_file.name
    return [ref(fn, getattr(c, 'file_id', 0), c.path_id) for c in P(o).m_Components]
def goname(o):
    try: return P(o).m_Name
    except Exception: return '?'
sn = {}
for o in env.objects:
    if o.type.name == 'MonoScript':
        try: sn[(o.assets_file.name, o.path_id)] = P(o).m_ClassName
        except Exception: pass
def scriptname(mb):
    fn = mb.assets_file.name; raw = mb.get_raw_data()
    fid, pid = struct.unpack_from('<iq', raw, 16)
    o = ref(fn, fid, pid)
    try: return P(o).m_ClassName
    except Exception: return '?'
def tfm(o):
    for c in comps(o):
        if c is not None and c.type.name in ('Transform', 'RectTransform'): return c
def path(o):
    t = tfm(o); fn = o.assets_file.name; names = []
    while t is not None:
        tt = P(t); names.append(goname(byid[(fn, tt.m_GameObject.path_id)]))
        f = tt.m_Father.path_id; t = byid.get((fn, f)) if f else None
    return '/'.join(reversed(names))
def qmul(a, b):
    x1, y1, z1, w1 = a; x2, y2, z2, w2 = b
    return (w1*x2+x1*w2+y1*z2-z1*y2, w1*y2-x1*z2+y1*w2+z1*x2, w1*z2+x1*y2-y1*x2+z1*w2, w1*w2-x1*x2-y1*y2-z1*z2)
def qrot(q, v):
    x, y, z, w = q; vx, vy, vz = v
    t = (2*(y*vz-z*vy), 2*(z*vx-x*vz), 2*(x*vy-y*vx))
    return (vx+w*t[0]+(y*t[2]-z*t[1]), vy+w*t[1]+(z*t[0]-x*t[2]), vz+w*t[2]+(x*t[1]-y*t[0]))
def local(tr):
    t = P(tr)
    return ((t.m_LocalPosition.x, t.m_LocalPosition.y, t.m_LocalPosition.z),
            (t.m_LocalRotation.x, t.m_LocalRotation.y, t.m_LocalRotation.z, t.m_LocalRotation.w),
            (t.m_LocalScale.x, t.m_LocalScale.y, t.m_LocalScale.z))
def world(tr):
    fn = tr.assets_file.name; t = P(tr); p, q, s = local(tr)
    if t.m_Father.path_id == 0: return p, q, s
    pp, pq, ps = world(byid[(fn, t.m_Father.path_id)])
    wp = qrot(pq, (p[0]*ps[0], p[1]*ps[1], p[2]*ps[2]))
    return (wp[0]+pp[0], wp[1]+pp[1], wp[2]+pp[2]), qmul(pq, q), (s[0]*ps[0], s[1]*ps[1], s[2]*ps[2])
def R(v, n=4): return [round(x, n) for x in v]
def tx(o, loc=False):
    tr = tfm(o); fn = o.assets_file.name
    p, q, s = (local if loc else world)(tr)
    par = P(tr).m_Father.path_id
    pn = goname(byid[(fn, P(byid[(fn, par)]).m_GameObject.path_id)]) if par else None
    return {'pos': R(p), 'quat_xyzw': R(q), 'scale': R(s), 'parent': pn, 'path': path(o)}
def gobj(fn, name, active=None):
    r = [o for o in env.objects if o.assets_file.name == fn and o.type.name == 'GameObject' and goname(o) == name]
    return r
def clipinfo(c):
    d = P(c); mx = 0
    for cv in list(d.m_RotationCurves) + list(d.m_PositionCurves) + list(d.m_ScaleCurves):
        if cv.curve.m_Curve: mx = max(mx, max(k.time for k in cv.curve.m_Curve))
    return {'name': d.m_Name, 'length_s': round(mx, 4), 'sample_rate': d.m_SampleRate, 'legacy': d.m_Legacy,
            'wrap_mode(0=default/once,1=once,2=loop,4=pingpong,8=clamp)': d.m_WrapMode,
            'events': [{'t': round(e.time, 4), 'fn': e.functionName} for e in d.m_Events]}
def keys(c, bone, kind, maxn=40):
    d = P(c); out = []
    for cv in getattr(d, kind):
        if cv.path == bone:
            for k in cv.curve.m_Curve[:maxn]:
                v = k.value; out.append([round(k.time, 4)] + [round(getattr(v, a), 4) for a in 'xyzw' if hasattr(v, a)])
    return out
def clipbyname(fn, name):
    for o in env.objects:
        if o.assets_file.name == fn and o.type.name == 'AnimationClip' and P(o).m_Name == name: return o
SA2 = 'sharedassets2.assets'
def raw_dump(o, start=28):
    """Generic dump: ints/floats and PPtr guesses with resolved names"""
    fn = o.assets_file.name; raw = o.get_raw_data(); n = len(raw)
    i = start; l = struct.unpack_from('<i', raw, i)[0]; i += 4 + ((l + 3)//4)*4
    out = []
    while i + 4 <= n:
        a = struct.unpack_from('<i', raw, i)[0]
        if i + 12 <= n and 0 <= a <= 8:
            p = struct.unpack_from('<q', raw, i + 4)[0]
            if 0 < p < 200000:
                nm = ''
                try:
                    ob = ref(fn, a, p)
                    if ob is not None:
                        nm = ob.type.name
                        if ob.type.name in ('Transform', 'GameObject'): nm += ':' + path(ob if ob.type.name == 'GameObject' else byid[(ob.assets_file.name, P(ob).m_GameObject.path_id)])
                        elif ob.type.name in ('AnimationClip', 'AudioClip'): nm += ':' + P(ob).m_Name
                except Exception: pass
                if nm or a in (2, 4):
                    out.append({'off': i, 'pptr': [a, p], 'what': nm}); i += 12; continue
        f = struct.unpack_from('<f', raw, i)[0]
        out.append({'off': i, 'i32': a, 'f32': round(f, 5) if 1e-4 < abs(f) < 1e5 else None}); i += 4
    return out
def mono(fn, cls):
    return [o for o in env.objects if o.assets_file.name == fn and o.type.name == 'MonoBehaviour' and scriptname(o) == cls]

res = {'father': {}, 'audio': {}, 'home': {}, 'notes': notes}
# ---------------- FATHER ----------------
L2 = 'level2'
fc = gobj(L2, 'Father_Character')[0]; fr = gobj(L2, 'Father@Rig 1')[0]
def comp_names(g): return [x.type.name + (':' + scriptname(x) if x.type.name == 'MonoBehaviour' else '') for x in comps(g) if x is not None]
father_obj = {'Father_Character': dict(tx(fc), local=tx(fc, True), active=P(fc).m_IsActive, components=comp_names(fc)),
              'Father@Rig 1': dict(tx(fr), local=tx(fr, True), active=P(fr).m_IsActive, components=comp_names(fr))}
anim = [c for c in comps(fc) if c.type.name == 'Animation'][0]; ad = P(anim)
father_clips = []
for x in ad.m_Animations:
    c = ref(L2, x.file_id, x.path_id)
    if c is not None: father_clips.append(clipinfo(c))
default_clip = ref(L2, ad.m_Animation.file_id, ad.m_Animation.path_id)
asrc = [c for c in comps(fc) if c.type.name == 'AudioSource'][0]; a = P(asrc)
catch_clip = clipbyname(SA2, 'Father@CatchingSonn')
catch = clipinfo(catch_clip)
catch['root_bone_Main_position_keys'] = keys(catch_clip, 'Main', 'm_PositionCurves')
catch['root_bone_Main_rotation_keys_xyzw'] = keys(catch_clip, 'Main', 'm_RotationCurves')
catch['hip_Root_M_position_first_last'] = [keys(catch_clip, 'Main/DeformationSystem/Root_M', 'm_PositionCurves')[0], keys(catch_clip, 'Main/DeformationSystem/Root_M', 'm_PositionCurves')[-1]]
tp = {}
for n in ['RiyadhFatherStartingPos', 'CairoFatherStartingPos', 'RiyadhFatherTargetPosition', 'CairoFatherTargetPosition', 'Riyadh_TargetPosition', 'Cairo_TargetPosition',
          'InitalCairoCamPosition', 'InitalCairoCamPositionLittleBack', 'CairoTargetCameraPosition', 'Camera_Initial_Focus', 'Main Camera']:
    r = gobj(L2, n)
    if r: tp[n] = tx(r[0])
themeaud_names = {}
res['father']['objects'] = father_obj
res['father']['animation_component'] = {'clips': father_clips, 'default_clip': P(default_clip).m_Name if default_clip else None,
    'play_automatically': ad.m_PlayAutomatically,
    'audio_source_clip': ('none' if a.m_audioClip.path_id == 0 else 'set'), 'audio_source_play_on_awake': a.m_PlayOnAwake, 'audio_source_volume': a.m_Volume}
res['father']['catch_clip'] = catch
res['father']['transform_points_world'] = tp
res['father']['ChaserController_raw'] = {str(o.path_id): raw_dump(o) for o in mono(L2, 'ChaserController')}
res['father']['GameController_raw'] = raw_dump(mono(L2, 'GameController')[0])
res['father']['CameraController_raw'] = raw_dump(mono(L2, 'CameraController')[0])
# Player caught clips
pl = {}
for n in ('Caught_NewWithEvent', 'Caught_Cut)', 'SonFalling2', 'Son_partial_Collision'):
    c = clipbyname(SA2, n)
    if c is None: continue
    ci = clipinfo(c)
    ci['Bind_Root_position_keys(local to Player/Mesh_Data)'] = keys(c, 'Joint_GRP/Bind_Joint_GRP/Bind_Root', 'm_PositionCurves', 12)
    ci['Bind_Root_rotation_keys_xyzw'] = keys(c, 'Joint_GRP/Bind_Joint_GRP/Bind_Root', 'm_RotationCurves', 12)
    pl[n] = ci
res['father']['player_caught_clips'] = pl
res['father']['player_prefab'] = None
pg = [o for o in env.objects if o.assets_file.name == SA2 and o.type.name == 'GameObject' and goname(o) == 'Player' and any(x is not None and x.type.name == 'MonoBehaviour' and scriptname(x) == 'PlayerController' for x in comps(o))]
if pg: res['father']['player_prefab'] = dict(tx(pg[0]), note='prefab root in sharedassets2; runtime placement set by code, not readable')
# ---------------- AUDIO ----------------
L1 = 'level1'
am = [o for o in mono(L1, 'AudioManager')][0]; raw = am.get_raw_data()
slot_names = "allDailyItemCollection beshtShield coinMagnet collectDailyItem doubleCoinItem flyingSandlePickUp rewardCollect slide rollDown footStep flyingSandleLand shopTap roadBloack allButtonPressed backButton newHighScore newHighSCoreInGamePlay jump sideFlip UNNAMED_between_sideFlip_and_laneSwitch laneSwitch laneSwithFailEnd laneSwitchFailBusCollider laneSwitchFailLastMovement speedBumpCollision playerHurt tapPlay fatherCatchSon fatherPartialCollision flyingSound tunnelsound barricadeSound movingVehicleCollision resumeTimer bystanderIndleAudio bystanderWalkingAudio dubai_bystanderIdleAudio dubai_bystanderWalkingAudio mapUnlockingAudio planeAddAudio planeColledAudio PaintingDown booster slower chestMove chestOpen chestRewards scoreUp reviveScreenSequence1 reviveScreenSequence2 reviveScreenSequence3 resultScreenSequence1 resultScreenSequence2 shieldBuy headstartBuy boostUpgrade".split()
src_names = "bgMusicSource soundsSource walkSoundSource voiceSoundSource inGameBgFlyingTunneSource splahScreenSource".split()
music = "bgGameplayMusic bgMainMenuMusic bgSplashScreenMusic".split()
def aclip(k):
    fid, pid = struct.unpack_from('<iq', raw, k); o = ref(L1, fid, pid)
    if o is None: return None
    return P(o).m_Name if o.type.name == 'AudioClip' else o.type.name
i = 32; slots = []; srcs = {}
for n in src_names:
    fid, pid = struct.unpack_from('<iq', raw, i); i += 12
    o = ref(L1, fid, pid); d = P(o)
    srcs[n] = {'volume': round(d.m_Volume, 3), 'loop': d.Loop, 'play_on_awake': d.m_PlayOnAwake, 'mute': d.Mute}
allnames = music + slot_names
while len(allnames) < 59: allnames.append('LAST_SLOT_UNNAMED_end_of_list')
for n in allnames[:59]:
    slots.append((n, aclip(i))); i += 12
assert i == 812, i
cnt = struct.unpack_from('<i', raw, i)[0]; i += 4
themes = []
for t in range(cnt):
    row = []
    for j in range(5): row.append(aclip(i)); i += 12
    themes.append(row)
tail = struct.unpack_from('<ff', raw, i); i += 8
single = aclip(i); i += 12; double = aclip(i); i += 12
coinvol, pool = struct.unpack_from('<fi', raw, i)
# method names from metadata string table (offset found by search)
meta = open(D + '/Managed/Metadata/global-metadata.dat', 'rb').read()
sig = b'AudioManager\0'
base = meta.find(b'ReduceBgMusicVolume\0')
seg = meta[base - 400: base + 2500].split(b'\0')
methods = [s.decode('ascii', 'ignore') for s in seg if re.match(rb'^(Play|Stop|Pause|Resume|Reduce|Reset|Init|Voice)', s)]
res['audio'] = {
    'audio_sources': srcs,
    'slots': [{'field': n, 'clip': c} for n, c in slots],
    'themeAudio_per_theme': {name: dict(zip(['bgMusic_game_start', 'fatherCatchSon', 'fatherPartialCollision', 'sonPartialCollision', 'tapPlay'], row))
                             for name, row in zip(['Riyadh', 'Cairo', 'Dubai', 'Paris'], themes)},
    'other_values': {'float_pair_at_end(bgMusicTransitionDuration?,testSFXPitch?)': R(tail), 'singleCoinSoundClip': single, 'doubleCoinSoundClip': double, 'coinVolume': round(coinvol, 3), 'coinAudioSourcePoolSize': pool},
    'AudioManager_method_names': methods,
    'sources_of_trigger_info': 'No call sites decoded. Trigger column is an inference from slot and method names only.'}
# name based inferred trigger
inf = {'jump': 'jump', 'sideFlip': 'side flip jump', 'slide': 'slide', 'rollDown': 'landing roll after slide/jump', 'footStep': 'walk source loop', 'laneSwitch': 'lane change',
 'laneSwithFailEnd': 'lane change blocked at edge', 'laneSwitchFailBusCollider': 'lane change blocked by bus', 'laneSwitchFailLastMovement': 'lane change blocked by last movement',
 'speedBumpCollision': 'speed bump', 'playerHurt': 'player hurt', 'tapPlay': 'tap play (themeAudio overrides per theme)', 'fatherCatchSon': 'father catches son (themeAudio overrides)',
 'fatherPartialCollision': 'father reacts to partial collision', 'barricadeSound': 'barricade collision', 'movingVehicleCollision': 'moving vehicle collision', 'roadBloack': 'roadblock collision',
 'coinMagnet': 'magnet power up', 'doubleCoinItem': '2x coins power up', 'beshtShield': 'shield power up', 'flyingSandlePickUp': 'flying sandal (jetpack) pickup', 'flyingSandleLand': 'flying sandal land',
 'flyingSound': 'flying loop (PlayInGameBgFlyingTunnel)', 'tunnelsound': 'tunnel bg', 'allButtonPressed': 'UI tap', 'backButton': 'UI back', 'shopTap': 'shop UI tap', 'newHighScore': 'result screen high score',
 'newHighSCoreInGamePlay': 'in-game new high score', 'resumeTimer': 'resume countdown', 'bystanderIndleAudio': 'bystander idle', 'bystanderWalkingAudio': 'bystander walking',
 'dubai_bystanderIdleAudio': 'Dubai bystander idle', 'dubai_bystanderWalkingAudio': 'Dubai bystander walking', 'scoreUp': 'score up', 'chestOpen': 'chest open', 'chestMove': 'chest move', 'chestRewards': 'chest reward',
 'booster': 'boost', 'slower': 'slow down', 'shieldBuy': 'shop buy shield', 'headstartBuy': 'shop buy headstart', 'boostUpgrade': 'boost upgrade', 'mapUnlockingAudio': 'map unlock', 'planeAddAudio': 'plane add',
 'planeColledAudio': 'plane collected', 'collectDailyItem': 'daily item', 'allDailyItemCollection': 'all daily items collected', 'rewardCollect': 'reward collect', 'PaintingDown': 'painting obstacle', 'reviveScreenSequence1': 'revive screen', 'resultScreenSequence1': 'result screen'}
for s in res['audio']['slots']:
    s['inferred_trigger_from_name_only'] = inf.get(s['field'])
notes.append('AudioManager call sites (which class/method plays each slot and under what condition) are NOT decoded: they live in il2cpp native code (libil2cpp.so) which this job did not disassemble. Slot to clip binding, themeAudio table and method names are exact; trigger text is an inference from names and is marked as such.')
notes.append('Field name list in the metadata is one short: one slot sits between sideFlip and laneSwitch with no name, and one clip follows boostUpgrade. They are exported as UNNAMED_* / LAST_SLOT_UNNAMED.')
notes.append('themeAudio element field order (bgMusic, fatherCatchSon, fatherPartialCollision, sonPartialCollision, tapPlay) is inferred from clip names; only sonPartialCollision is a named field in the metadata.')
# ---------------- HOME ----------------
home = res['home']
mesh_data = [o for o in env.objects if o.assets_file.name == SA2 and o.type.name == 'GameObject' and goname(o) == 'Mesh_Data' and any(x is not None and x.type.name == 'Animation' for x in comps(o)) and path(o).startswith('Player/')][0]
iac = [c for c in comps(mesh_data) if c is not None and c.type.name == 'MonoBehaviour' and scriptname(c) == 'IdleAnimationController'][0]
r = iac.get_raw_data(); ints = struct.unpack('<%di' % (len(r)//4), r)
def clipn(k): 
    c = byid.get((SA2, k)); return clipinfo(c) if c else None
idle_raw = raw_dump(iac)
# fixed layout (verified by decode): [Animation PPtr][breathing[1]][idle[1]][celebration][min,max,float]
pp = [(ints[i+1]) for i in range(len(ints)-2) if ints[i] == 0 and (SA2, ints[i+1]) in byid and byid[(SA2, ints[i+1])].type.name == 'AnimationClip']
fl = struct.unpack_from('<fff', r, 88)
home['IdleAnimationController'] = {'animation_clips_in_order_breathing_idle_celebration': [clipn(p) for p in pp[:3]],
    'min_breathing_delay': round(fl[0], 3), 'max_breathing_delay': round(fl[1], 3), 'third_float(blend/fade?)': round(fl[2], 3), 'raw': idle_raw}
anim_c = [c for c in comps(mesh_data) if c is not None and c.type.name == 'Animation'][0]; d = P(anim_c)
home['boy_animation_component'] = {'type': 'legacy Animation (NO Animator state machine, so no state names; clips are played by name by IdleAnimationController)',
    'default_clip': P(byid[(SA2, d.m_Animation.path_id)]).m_Name, 'play_automatically': d.m_PlayAutomatically,
    'clips': [P(byid[(SA2, x.path_id)]).m_Name for x in d.m_Animations if (SA2, x.path_id) in byid]}
phones = [o for o in env.objects if o.assets_file.name == SA2 and o.type.name == 'GameObject' and goname(o) in ('phone', 'boy_phone') and path(o).startswith('Player/')]
home['phone_prop'] = [{'name': goname(o), 'path': path(o), 'self_active': P(o).m_IsActive, 'components': comp_names(o), 'local': tx(o, True)} for o in phones]
home['boy_transform'] = {'player_prefab_root(root with scale .3)': res['father']['player_prefab'],
    'note': 'Scale 0.3 confirmed. Runtime home position/yaw is set in code (not decodable here). Candidate anchors from the scene are listed under camera.scene_anchors.'}
mc = gobj(L2, 'Main Camera')[0]; cam = [c for c in comps(mc) if c.type.name == 'Camera'][0]; cd = P(cam)
home['camera'] = {'Main Camera at scene load': dict(tx(mc), fov=round(cd.field_of_view, 3), near=round(cd.near_clip_plane, 3), far=round(cd.far_clip_plane, 3),
                                                    clear_flags=cd.m_ClearFlags, bg_rgb=R((cd.m_BackGroundColor.r, cd.m_BackGroundColor.g, cd.m_BackGroundColor.b), 4)),
    'scene_anchors': tp}
rt = mono(L2, 'RoadTheme')[0]; rr = rt.get_raw_data()
cols = []
for k in range(112, 112 + 9*16, 16): cols.append(R(struct.unpack_from('<4f', rr, k)))
cn = ['riyadhBackGroundColor', 'cairoBackGroundColor', 'cairoCameraBackGroundColor', 'dubaiBackGroundColor', 'dubaiCameraBackGroundColor', 'parishBackGroundColor', 'parishCameraBackGroundColor', 'Museum_parishBackGroundColor', 'Museum_parishCameraBackGroundColor']
home['background_colors_rgba_by_RoadTheme_field(order inferred from metadata names)'] = dict(zip(cn, cols))
home['fog_and_far_raw_floats_RoadTheme_tail(order inferred)'] = R(struct.unpack_from('<8f', rr, 604), 2) if len(rr) >= 636 else None
home['RoadTheme_raw'] = raw_dump(rt)
home['clip_speed_and_loop'] = {'ANIM_Azuz_mainMenuidle': clipn(1533), 'ANIM_Azuz_mainMenuKurta(breathing)': clipn(1532), 'New_celebration': clipn(1536),
    'speed': 1.0, 'speed_note': 'No speed field found on the Animation component or controller (legacy Animation default 1.0).'}
notes.append('Home camera per city: only one Main Camera exists in the scene (static at scene load). Per-city camera position is not stored as data. Per-city values available are the background colours and the CameraController start-run anchors (InitalCairoCamPosition, LittleBack, CairoTargetCameraPosition). Anything city specific beyond that is set in code.')
notes.append('Boy home world position and yaw: set at runtime. Dubai and Paris father start/target: ChaserController and GameController only reference Riyadh and Cairo father points, so Dubai and Paris most likely reuse the Cairo points (inference).')
notes.append('Camera move at catch: not found as data. The camera uses CameraController state/anchors; catch camera behaviour is code.')
json.dump(res, open(OUT + '/alnahsha_scene_export.json', 'w'), indent=1, default=str)
print('ok', os.path.getsize(OUT + '/alnahsha_scene_export.json'))
