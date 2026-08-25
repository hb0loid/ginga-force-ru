import pickle, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import func as F
X = pickle.load(open('build/xrefs.pkl','rb'))
C = X['calls']

def calls_from(fstart):
    f = F.find(fstart)
    out = []
    for callee, callers in C.items():
        for a in callers:
            if f[0] <= a < f[1]:
                out.append((a, callee))
    return sorted(out)

if __name__ == '__main__':
    for arg in sys.argv[1:]:
        s = int(arg, 16)
        f = F.find(s)
        print('=== func 0x%x - 0x%x (size %d) ===' % (f[0], f[1], f[1]-f[0]))
        for a, c in calls_from(s):
            tag = ''
            if 0x3a9000 <= c <= 0x3b8000: tag = '   <-- crypto region'
            print('   0x%-8x -> 0x%-8x%s' % (a, c, tag))
