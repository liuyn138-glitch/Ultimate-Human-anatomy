"""Distance for already disjoint triangle soups. All witnesses are in native mm."""
import numpy as np

from tools.cross_surfaces import candidates, batches
from .surfaces import require


def dot(a,b):
    return np.einsum("ij,ij->i",a,b)


def closest_features(u,v):
    """One closest point pair per disjoint triangle pair, including edge interiors."""
    n=len(u)
    left,right=u[:,0].copy(),v[:,0].copy()
    best=dot(left-right,left-right)

    def store(p,q,mask):
        d=dot(p-q,p-q)
        k=mask & (d<best)
        best[k],left[k],right[k]=d[k],p[k],q[k]

    for a,b,reverse in ((u,v,False),(v,u,True)):
        x,y,z=b.transpose(1,0,2)
        nr=np.cross(y-x,z-x)
        den=dot(nr,nr)
        require((den>0).all(),"degenerate surface")
        for p in a.transpose(1,0,2):
            proj=p-nr*(dot(p-x,nr)/den)[:,None]
            inside=np.ones(n,bool)
            for i in range(3):
                t=b[:,i]
                e=b[:,(i+1)%3]-t
                inside &= dot(np.cross(e,proj-t),nr)>=0
                q=t+np.clip(dot(p-t,e)/dot(e,e),0,1)[:,None]*e
                store(q,p,True) if reverse else store(p,q,True)
            store(proj,p,inside) if reverse else store(p,proj,inside)
    for i in range(3):
        a=u[:,i]
        d=u[:,(i+1)%3]-a
        for j in range(3):
            b=v[:,j]
            e=v[:,(j+1)%3]-b
            normal=np.cross(d,e)
            den=dot(normal,normal)
            # Parallel segments have endpoint-based minimizers, tested above.
            mask=den>0
            s=np.divide(dot(np.cross(b-a,e),normal),den,out=np.zeros(n),where=mask)
            t=np.divide(dot(np.cross(b-a,d),normal),den,out=np.zeros(n),where=mask)
            take=mask & (s>0)&(s<1)&(t>0)&(t<1)
            store(a+d*s[:,None],b+e*t[:,None],take)
    return best,left,right


def nearest(first,others):
    """A sampled point pair gives an upper bound only. Search *all* boxes closer than that."""
    p,f=first
    keys=list(others)
    require(keys,"no comparison surfaces")
    blocks=[others[k][0][others[k][1]] for k in keys]
    ends=np.cumsum([len(b) for b in blocks])
    a,b=p[f],np.concatenate(blocks)
    upper=np.inf
    left=p[::max(1,len(p)//250)]
    # Cheap upper bound using sampled vertices, even for a union of unrelated surfaces.
    for _,(q,_) in others.items():
        for k in range(0,len(q),1024):
            delta=left[:,None]-q[None,k:k+1024]
            upper=min(upper,np.einsum("ijk,ijk->ij",delta,delta).min())
    require(0<upper<np.inf,"surfaces must be disjoint")
    radius=float(np.sqrt(upper))+1e-9
    merged=np.concatenate((a,b))
    lo,hi=merged.min(1),merged.max(1)
    lo[:len(a)]-=radius
    hi[:len(a)]+=radius
    owners=(np.arange(len(merged))>=len(a)).astype(np.int32)
    best=np.inf
    result=None
    for i,j in batches(candidates(np.stack((lo,hi),axis=1),owners),size=6000):
        j=j-len(a)
        require((i<len(a)).all() and (j>=0).all(),"inconsistent tags")
        # Re-evaluate unpadded bounds to shrink the candidate list as the best improves.
        u,v=a[i],b[j]
        near=np.maximum(0,np.maximum(u.min(1)-v.max(1),v.min(1)-u.max(1)))
        guard=np.sqrt(min(upper,best))+1e-9
        ok=dot(near,near)<=guard**2
        if not ok.any():
            continue
        d,x,y=closest_features(u[ok],v[ok])
        k=np.argmin(d)
        if d[k]<best:
            best=d[k]
            pos=int(j[ok][k])
            mesh=int(np.searchsorted(ends,pos,side="right"))
            result=dict(gap_mm=float(np.sqrt(best)),other=keys[mesh],
                        point_mm=x[k].tolist(),other_point_mm=y[k].tolist(),
                        triangle=int(i[ok][k])+1,other_triangle=pos+1-int(ends[mesh-1] if mesh else 0))
    require(result and 0<result["gap_mm"]<=radius,"distance inconsistency")
    return result
