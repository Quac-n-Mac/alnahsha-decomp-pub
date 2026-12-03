import UnityPy,json,sys,io,base64,os,re
import numpy as np
from UnityPy.helpers.MeshHelper import MeshHandler
from PIL import Image
DATA=sys.argv[1]; OUT=sys.argv[2]
TARGETS={1:'BusSingle',8:'AutoRikshaSingle',9:'MovingAutoRiksha',10:'FoodCartLeft',11:'FoodCartRight',14:'Barricade_Jump',15:'Barricade_Slide',16:'Favabean_Pot',17:'Flower_Bush',20:'Square_Bush',19:'Round_Bush',24:'MovingGolfCar',23:'StaticGolfCar',26:'MovingTaxi',29:'SurfBoard',31:'DM_Barricade_Jump',32:'DM_Barricade_Slide',60:'DM_Cart_Jump',36:'Bike_Paris',39:'BarricadeSlide_Paris',40:'BarricadeWaterPuddle_Paris',44:'HandWithMobileJump_Paris',58:'Idle_Bus_Forward',2:'MovingCar',3:'MovingBus',21:'StaticTrain'}
env=UnityPy.load(os.path.join(DATA,'data.unity3d'),os.path.join(DATA,'sharedassets0.resource'))
byid={}
for o in env.objects: byid[(o.assets_file.name,o.path_id)]=o
print('objects',len(byid),flush=True)
# GameObject name index
gos={}
for o in env.objects:
    if o.type.name=='GameObject':
        try:n=o.parse_as_object().m_Name
        except Exception: continue
        gos.setdefault(n,[]).append(o)
def comps(fn,g):
    r=[]
    for c in g.m_Components:
        o=byid.get((fn,c.path_id))
        if o is None:
            try:o=c.deref()
            except Exception:o=None
        if o is not None:r.append(o)
    return r
def tf_of(fn,g):
    for o in comps(fn,g):
        if o.type.name in('Transform','RectTransform'):return o
def qmat(q,p,s):
    x,y,z,w=q;n=(x*x+y*y+z*z+w*w)**.5 or 1;x,y,z,w=x/n,y/n,z/n,w/n
    R=np.array([[1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w)],[2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w)],[2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y)]])
    M=np.eye(4);M[:3,:3]=R*np.array(s);M[:3,3]=p;return M
def isroot(o):
    g=o.parse_as_object();t=tf_of(o.assets_file.name,g)
    return t is not None and t.parse_as_object().m_Father.path_id==0
meshes=[];meshidx={};texs=[];texidx={}
def get_mesh(ptr):
    try:ob=ptr.deref()
    except Exception:return None
    if ob is None:return None
    k=(ob.assets_file.name,ob.path_id)
    if k in meshidx:return meshidx[k]
    m=ob.read();h=MeshHandler(m);h.process()
    V=np.array(h.m_Vertices,dtype=float).reshape(-1,3)
    if not len(V):return None
    uv=np.array(h.m_UV0,dtype=float).reshape(-1,2) if h.m_UV0 is not None and len(h.m_UV0) else np.zeros((len(V),2))
    d={'v':[round(float(x),4) for x in V.reshape(-1)],'uv':[round(float(x),4) for x in uv.reshape(-1)],'f':[int(x) for x in h.m_IndexBuffer]}
    if h.m_Normals is not None and len(h.m_Normals):d['n']=[round(float(x),3) for x in np.array(h.m_Normals).reshape(-1)]
    d['_name']=m.m_Name
    meshes.append(d);meshidx[k]=len(meshes)-1;return meshidx[k]
def get_tex(ptr):
    try:ob=ptr.deref()
    except Exception:return -1
    if ob is None:return -1
    k=(ob.assets_file.name,ob.path_id)
    if k in texidx:return texidx[k]
    try:
        im=ob.read().image.convert('RGBA')
        if max(im.size)>256:
            r=256/max(im.size);im=im.resize((max(1,int(im.width*r)),max(1,int(im.height*r))),Image.LANCZOS)
        b=io.BytesIO();im.save(b,'PNG',optimize=True);texs.append(base64.b64encode(b.getvalue()).decode())
    except Exception as e:
        print('  tex fail',k,repr(e)[:80]);texidx[k]=-1;return -1
    texidx[k]=len(texs)-1;return texidx[k]
def mat_info(ptr):
    c=[1,1,1,1];t=-1
    try:
        ob=ptr.deref()
        if ob is None:return c,t
        m=ob.parse_as_object()
        for k,v in m.m_SavedProperties.m_Colors:
            if k=='_Color':c=[round(float(v.r),4),round(float(v.g),4),round(float(v.b),4),round(float(v.a),4)]
        for k,v in m.m_SavedProperties.m_TexEnvs:
            if k in('_MainTex','_BaseMap') and v.m_Texture.path_id:t=get_tex(v.m_Texture);break
    except Exception as e:print('  mat fail',repr(e)[:80])
    return c,t
def export(root):
    fn=root.assets_file.name;parts=[];skinned=0;fails=[];bmin=np.full(3,1e9);bmax=np.full(3,-1e9)
    def rec(g_o,Wp,top):
        nonlocal skinned,bmin,bmax
        g=g_o.parse_as_object();t=tf_of(fn,g);tr=t.parse_as_object()
        p=[tr.m_LocalPosition.x,tr.m_LocalPosition.y,tr.m_LocalPosition.z];q=[tr.m_LocalRotation.x,tr.m_LocalRotation.y,tr.m_LocalRotation.z,tr.m_LocalRotation.w];s=[tr.m_LocalScale.x,tr.m_LocalScale.y,tr.m_LocalScale.z]
        if top:p,q,s=[0,0,0],[0,0,0,1],[1,1,1]
        L=qmat(q,p,s);W=L if Wp is None else Wp@L
        cs=comps(fn,g);mf=[c for c in cs if c.type.name=='MeshFilter'];mr=[c for c in cs if c.type.name=='MeshRenderer']
        if any(c.type.name=='SkinnedMeshRenderer' for c in cs):skinned+=1
        if mf and mr:
            try:
                mfo=mf[0].parse_as_object();mro=mr[0].parse_as_object()
                mi=get_mesh(mfo.m_Mesh)
                if mi is None:raise Exception('mesh unreadable')
                col,tx=mat_info(mro.m_Materials[0]) if len(mro.m_Materials) else ([1,1,1,1],-1)
                parts.append({'m':mi,'p':[round(float(x),5) for x in p],'q':[round(float(x),6) for x in q],'s':[round(float(x),5) for x in s],'t':tx,'c':col,'_n':g.m_Name,'_W':W,'_nm':len(mro.m_Materials)})
                V=np.array(meshes[mi]['v']).reshape(-1,3);Vw=(np.c_[V,np.ones(len(V))]@W.T)[:,:3];bmin=np.minimum(bmin,Vw.min(0));bmax=np.maximum(bmax,Vw.max(0))
            except Exception as e:fails.append((g.m_Name,repr(e)[:100]))
        for ch in tr.m_Children:
            co=ch.deref() if (fn,ch.path_id) not in byid else byid[(fn,ch.path_id)]
            cg=byid.get((fn,co.parse_as_object().m_GameObject.path_id))
            if cg is not None:rec(cg,W,False)
    rec(root,None,True)
    return parts,skinned,fails,bmin,bmax
# NOTE: part p/q/s are the node's LOCAL TRS; spec asks parts relative to prefab root, so replace with composed world-in-root values
def decompose(W):
    S=np.array([np.linalg.norm(W[:3,i]) for i in range(3)]);R=W[:3,:3]/np.where(S==0,1,S)
    if np.linalg.det(R)<0:S[0]=-S[0];R[:,0]=-R[:,0]
    m=R;tr=np.trace(m)
    if tr>0:s_=(tr+1)**.5*2;w=.25*s_;x=(m[2,1]-m[1,2])/s_;y=(m[0,2]-m[2,0])/s_;z=(m[1,0]-m[0,1])/s_
    elif m[0,0]>m[1,1] and m[0,0]>m[2,2]:s_=(1+m[0,0]-m[1,1]-m[2,2])**.5*2;w=(m[2,1]-m[1,2])/s_;x=.25*s_;y=(m[0,1]+m[1,0])/s_;z=(m[0,2]+m[2,0])/s_
    elif m[1,1]>m[2,2]:s_=(1+m[1,1]-m[0,0]-m[2,2])**.5*2;w=(m[0,2]-m[2,0])/s_;x=(m[0,1]+m[1,0])/s_;y=.25*s_;z=(m[1,2]+m[2,1])/s_
    else:s_=(1+m[2,2]-m[0,0]-m[1,1])**.5*2;w=(m[1,0]-m[0,1])/s_;x=(m[0,2]+m[2,0])/s_;y=(m[1,2]+m[2,1])/s_;z=.25*s_
    return W[:3,3].tolist(),[x,y,z,w],S.tolist()
result={'parts':{},'meshes':None,'tex':None};report=[]
for tid,name in TARGETS.items():
    ALIAS={'BusSingle':'Bus-Single','AutoRikshaSingle':'Autoriksha','MovingAutoRiksha':'MovingAutoriksha','DM_Barricade_Jump':'DM_BarricadeJump','DM_Barricade_Slide':'DM_BarricadeSlide','SurfBoard':'SurfBoard_1','HandWithMobileJump_Paris':'PhoneHand_Obstacle','Idle_Bus_Forward':'Idle_Bus_Forward_Updated'}
    norm=lambda x:re.sub(r'[^a-z0-9]','',x.lower())
    used=name
    cand=gos.get(name,[])
    if not cand:
        cand=[o for n,l in gos.items() if norm(n)==norm(name) for o in l]
    if not cand and name in ALIAS:
        used=ALIAS[name];cand=gos.get(used,[])
    if not cand:
        near=[n for n in gos if name.lower().split('_')[0] in n.lower()][:8]
        report.append((tid,name,'NOT FOUND',near));print(tid,name,'NOT FOUND, near:',near,flush=True);continue
    roots=[o for o in cand if isroot(o)]
    pool=roots or cand
    best=None
    for o in pool:
        try:r=export(o)
        except Exception as e:
            print('  export fail',name,o.assets_file.name,o.path_id,repr(e)[:100]);continue
        if best is None or len(r[0])>len(best[1][0]):best=(o,r)
    if best is None:report.append((tid,name,'EXPORT FAILED',len(pool)));continue
    o,(parts,sk,fails,bmin,bmax)=best
    outp=[]
    for pt in parts:
        p,q,s=decompose(pt['_W'])
        outp.append({'n':pt['_n'],'m':pt['m'],'p':[round(float(x),5) for x in p],'q':[round(float(x),6) for x in q],'s':[round(float(x),5) for x in s],'t':pt['t'],'c':pt['c']})
    result['parts'][str(tid)]=outp
    dims=(bmax-bmin).round(3).tolist() if parts else None
    report.append((tid,name,'ok' if parts else 'NO MESH PARTS',{'matched_name':used,'candidates':len(cand),'roots':len(roots),'file':o.assets_file.name,'pid':o.path_id,'parts':len(parts),'failed_parts':fails,'skinned_nodes':sk,'multi_mat_parts':sum(1 for p in parts if p['_nm']>1),'bounds_whl':dims}))
    print(tid,name,report[-1][2],report[-1][3],flush=True)
for m in meshes:m.pop('_name',None)
result['meshes']=meshes;result['tex']=texs
os.makedirs(OUT,exist_ok=True)
json.dump(result,open(os.path.join(OUT,'meshes.json'),'w'),separators=(',',':'))
json.dump(report,open(os.path.join(OUT,'report.json'),'w'),indent=1,default=str)
print('meshes',len(meshes),'tex',len(texs),'bytes',os.path.getsize(os.path.join(OUT,'meshes.json')))
