import sys,os,math;sys.path.insert(0,'.')
import nhlsave
from rostermod import DB
S=os.path.expanduser('~/mnt/NHL 24/user/home/1000/savedata/CUSA37933/')
d=DB(nhlsave.Roster(S+'RosterCustom3').db)
T=d.tabs['dSvy']; f={x[0]:x for x in T.fields}
byw={}
for i in range(T.n): byw.setdefault(d.get(T,f,i,'wBIz'),i)
ids={}
for i in range(d.P.n): ids.setdefault(d.player_get(i,'oazN'),[]).append(i)
K="acceleration agility jumping stamina strength aggression balance bodyChecking defensiveAwareness handeye deking discipline durability endurance faceoffs offensiveAwareness passing poise puckControl shotBlocking slapshotAccuracy slapshotPower speed fightingSkill stickChecking wristshotAccuracy wristshotPower shotRecover".split()
ea=[]
for l in open('../data/ea.txt'):
    p=l.strip().split('|')
    if p[4]=='G': continue
    eid=int(p[0])
    if eid not in ids: continue
    pi=ids[eid][0]; r=byw.get(d.player_get(pi,'wBIz'))
    if r is None: continue
    ea.append((r,[int(x) for x in p[8].split(',')],p[2],int(p[3])))
print(len(ea),'skaters linked')
cols=[x[0] for x in T.fields if x[1]==3 and x[3]==7]
def corr(a,b):
    n=len(a);ma=sum(a)/n;mb=sum(b)/n
    sa=math.sqrt(sum((x-ma)**2 for x in a));sb=math.sqrt(sum((y-mb)**2 for y in b))
    return sum((x-ma)*(y-mb) for x,y in zip(a,b))/(sa*sb) if sa and sb else 0
usable=[k for k in range(len(K)) if len({e[1][k] for e in ea})>3]
M={}
for c in cols:
    cv=[d.get(T,f,r,c) for r,_,_,_ in ea]
    M[c]=sorted(((corr(cv,[e[1][k] for e in ea]),K[k]) for k in usable),reverse=True)[:3]
for c in sorted(M,key=lambda c:-M[c][0][0]): print(c,[(round(a,2),b) for a,b in M[c]])

print('--- MAE based')
def mae(a,b): return sum(abs(x-y) for x,y in zip(a,b))/len(a)
tab={}
for c in cols:
    cv=[d.get(T,f,r,c) for r,_,_,_ in ea]
    tab[c]=sorted((mae(cv,[e[1][k] for e in ea]),K[k]) for k in usable)[:3]
for c in sorted(tab,key=lambda c:tab[c][0][0]): print(c,[(round(a,1),b) for a,b in tab[c]])

print('--- NNLS')
import numpy as np
X=np.array([[e[1][k] for k in usable] for e in ea],float)
names=[K[k] for k in usable]
def nnls(X,y,it=3000):
    Xc=np.hstack([X,np.ones((len(X),1))])
    w=np.zeros(Xc.shape[1]); 
    H=Xc.T@Xc; g=Xc.T@y
    for _ in range(it):
        for j in range(Xc.shape[1]):
            r=g[j]-H[j]@w+H[j,j]*w[j]
            w[j]=max(0,r/H[j,j]) if j<Xc.shape[1]-1 else r/H[j,j]
    return w
good=[c for c in cols if tab[c][0][0]<5]
asg={}
for c in good:
    y=np.array([d.get(T,f,r,c) for r,_,_,_ in ea],float)
    w=nnls(X,y)
    top=sorted(zip(w[:-1],names),reverse=True)[:3]
    pred=np.hstack([X,np.ones((len(X),1))])@w
    print(c,[(round(a,2),b) for a,b in top],'resid',round(float(np.mean(abs(pred-y))),2))
