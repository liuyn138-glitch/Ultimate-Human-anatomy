"""Ordered lumen section processing. Identity and direction must be supplied explicitly."""
from dataclasses import dataclass
import numpy as np
from .surfaces import unit, require, measure_closed, disk


@dataclass
class Section:
    station: int
    xy: np.ndarray


@dataclass
class Track:
    origins: np.ndarray
    tangents: np.ndarray
    basis: np.ndarray
    arclength: np.ndarray

    @classmethod
    def create(cls, p, t):
        p, t = np.asarray(p,float), np.asarray(t,float)
        require(p.shape==t.shape and len(p)>1 and p.ndim==2 and p.shape[1]==3 and
                np.isfinite(p).all() and np.isfinite(t).all(), "invalid track")
        t = np.array([unit(v) for v in t])
        s = np.linalg.norm(np.diff(p,axis=0),axis=1)
        require(s.min()>0, "repeated path point")
        require(np.all(np.sum((t[1:]+t[:-1])*np.diff(p,axis=0),axis=1)>0),
                "inconsistent path orientation")
        return cls(p,t,transport(t),np.r_[0.,np.cumsum(s)])

    def world(self, station, xy):
        return self.origins[station]+xy@self.basis[station]


def transport(tangents):
    """Rotation-minimizing frames via successive shortest rotations of the tangents."""
    first = tangents[0]
    u = unit(np.cross(first,np.eye(3)[np.argmin(abs(first))]))
    out = [(u,np.cross(first,u))]
    for a,b in zip(tangents,tangents[1:]):
        v = np.cross(a,b)
        d = float(1+a@b)
        require(d>1e-8, "ambiguous antiparallel tangents")
        vu = np.cross(v,u)
        candidate = u+vu+np.cross(v,vu)/d
        u = unit(candidate-b*(b@candidate))
        out.append((u,np.cross(b,u)))
    return np.array(out)


def cross2(a,b):
    return a[...,0]*b[...,1]-a[...,1]*b[...,0]


def polygon(xy):
    """Signed area and centroid. Center the arithmetic for distant coordinate origins."""
    require(xy.ndim==2 and xy.shape[1]==2 and len(xy)>=3 and np.isfinite(xy).all(), "invalid contour")
    center = xy.mean(0)
    p = xy-center
    q = np.roll(p,-1,axis=0)
    weights = cross2(p,q)
    twice = weights.sum()
    require(abs(twice)>1e-14*np.sum(p*p), "zero polygon area")
    return float(twice*.5), center+((p+q)*weights[:,None]).sum(0)/(3*twice)


def simple(xy):
    """Reject zero edges, immediate backtracking and intersections of non-neighbours."""
    polygon(xy)
    q = np.roll(xy,-1,axis=0)
    d = q-xy
    scale = np.ptp(xy,axis=0).max()
    tol = 1e-12*scale
    require(np.linalg.norm(d,axis=1).min()>tol, "coincident contour points")
    before = np.roll(d,1,axis=0)
    require(not np.any((abs(cross2(before,d))<=tol*scale) & ((before*d).sum(1)<0)),
            "backtracking contour")
    i,j = np.triu_indices(len(xy),2)
    use = ~((i==0)&(j==len(xy)-1))
    i,j = i[use], j[use]
    lo,hi = np.minimum(xy,q),np.maximum(xy,q)
    hit = ((lo[i] <= hi[j]+tol)&(lo[j] <= hi[i]+tol)).all(1)
    i,j = i[hit],j[hit]
    def same_side(i,j):
        a = cross2(d[i],xy[j]-xy[i])
        b = cross2(d[i],q[j]-xy[i])
        return ((a>tol*scale)&(b>tol*scale)) | ((a< -tol*scale)&(b< -tol*scale))
    require(np.all(same_side(i,j)|same_side(j,i)), "self-crossing contour")


def resample(xy, n):
    require(isinstance(n,int) and n>=3, "invalid sampling count")
    p = np.vstack((xy,xy[0]))
    s = np.r_[0.,np.cumsum(np.linalg.norm(np.diff(p,axis=0),axis=1))]
    require(np.all(np.diff(s)>0), "zero length")
    return np.vstack([np.interp(np.arange(n)*s[-1]/n,s,coord) for coord in p.T]).T


def align(left, right):
    """Cyclic correspondence only. Never reverse winding or rotate the anatomy."""
    require(left.shape==right.shape, "incompatible ring samples")
    a,b = left-left.mean(0),right-right.mean(0)
    j=np.arange(len(a))
    scores=np.sum((a[None]-b[(j[None]+j[:,None])%len(a)])**2, axis=(1,2))
    return np.roll(right,-int(np.argmin(scores)),axis=0)


def sample_pair(left, right, n):
    simple(left)
    simple(right)
    require(polygon(left)[0]>0 and polygon(right)[0]>0, "inconsistent orientation")
    a,b = resample(left,n),resample(right,n)
    return a,align(a,b)


def interpolate(track, left, right, k, n, method):
    """Predict one held-out contour from adjacent annotations plus the known path only."""
    i,j = left.station,right.station
    require(0<=i<k<j<len(track.origins), "out of station order")
    s=track.arclength
    f=(s[k]-s[i])/(s[j]-s[i])
    a,b=sample_pair(left.xy,right.xy,n)
    if method=="transport":
        predicted=(1-f)*a+f*b
    elif method=="chord":
        xyz=(1-f)*track.world(i,a)+f*track.world(j,b)
        predicted=(xyz-track.origins[k])@track.basis[k].T
    else:
        raise ValueError("unknown interpolator")
    simple(predicted)
    require(polygon(predicted)[0]>0,"reversed prediction")
    return predicted


def distances(samples,ring):
    """Distance to polyline segments, not to discretization vertices."""
    d = np.roll(ring,-1,axis=0)-ring
    require(np.all((d*d).sum(1)>0), "collapsed segment")
    p = samples[:,None,:]-ring[None,:,:]
    f=np.clip(np.einsum("pki,ki->pk",p,d)/(d*d).sum(1),0,1)
    v=p-f[:,:,None]*d
    return np.sqrt(np.einsum("pki,pki->pk",v,v).min(1))


def error(truth, proposed, samples=256):
    a, center=polygon(truth)
    b, other=polygon(proposed)
    require(min(a,b)>0,"expected positive area")
    r=np.sqrt(a/np.pi)
    d1=distances(resample(truth,samples),proposed)
    d2=distances(resample(proposed,samples),truth)
    return dict(relative_area_error=abs(b/a-1), relative_centroid_distance=float(np.linalg.norm(other-center)/r),
                symmetric_p95_distance=float(max(np.quantile(d1,.95),np.quantile(d2,.95))/r))


def triangles(stations, n):
    """Unbranched tube. End rings are counter-clockwise when viewed along the outward end normal."""
    require(stations>=2 and n>=3, "insufficient rings")
    faces=[]
    for k in range(stations-1):
        for i in range(n):
            a,b=k*n+i,k*n+(i+1)%n
            faces.extend(((a,b,b+n),(a,b+n,a+n)))
    walls=np.array(faces,dtype=np.int64)
    cap0,cap1=[],[]
    for i in range(n):
        j=(i+1)%n
        cap0.append((stations*n,j,i))
        cap1.append((stations*n+1,(stations-1)*n+i,(stations-1)*n+j))
    return walls,np.array(cap0,dtype=np.int64),np.array(cap1,dtype=np.int64)


def loft(track, sections, n, scale=1.0):
    require(np.isfinite(scale) and 0<scale<=1 and len(sections)>=2, "invalid contraction or sections")
    world, planar = [], []
    prev=-1
    for r in sections:
        require(prev<r.station<len(track.origins), "non-increasing stations")
        simple(r.xy)
        area,center=polygon(r.xy)
        require(area>0,"reverse orientation")
        sampled=resample(center+(r.xy-center)*scale,n)
        if planar:
            sampled=align(planar[-1],sampled)
        simple(sampled)
        planar.append(sampled)
        world.append(track.world(r.station,sampled))
        prev=r.station
    centers=[]
    for k in (0,-1):
        _,center=polygon(planar[k])
        rel=planar[k]-center
        require(np.min(cross2(rel,np.roll(rel,-1,axis=0)))>0,"cap not star shaped about its centroid")
        centers.append(track.world(sections[k].station,center))
    points=np.vstack(world+centers)
    parts=triangles(len(sections),n)
    f=np.vstack(parts)
    metrics=measure_closed(points,f)
    for cap,k,sign in zip(parts[1:],(0,-1),(-1,1)):
        index,inv=np.unique(cap,return_inverse=True)
        _,normal,center,_,_=disk(points[index],inv.reshape(-1,3))
        require(normal@track.tangents[sections[k].station]*sign>.99999,"port normal mismatch")
    return points,parts,metrics
