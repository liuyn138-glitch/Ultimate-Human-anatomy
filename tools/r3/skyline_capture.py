"""Optional trace reproduction. Prepare new diagnostic copies for a pinned upstream revision.
No download, compilation, execution of vendor code or editing of a checkout.
"""
import argparse
from hashlib import sha256
from pathlib import Path

FLOW = "cvOneDBFSolver.cxx"
LU = "cvOneDSkylineLinearSolver.cxx"
INPUTS = {
    FLOW: "95f73069f6bd4339b6e6d8f9568abb4ed33ac322c502e4e7673b106fae239699",
    LU: "f6fe618dabb623f203c9963ac03859b4fd7135979a6c96c53e4654850aff0a6f",
}
OUTPUTS = {
    ("trace", FLOW): "dd3265375ddcfd15d4063e2373ddf9c33f5d4dd85321a80734d41ec5d43338e1",
    ("trace", LU): "a05f43beb30f2edb47db000916c5b098010ee0e7c28b52cf05b491360ef44cba",
    ("guard", LU): "c3dba85048990cdff2a50dbacdd5064dff3193e42383a7e93aaa10b9a1b5a43b",
}
AUDIT = r'''      auto audit = [&](const char *stage, cvOneDFEAVector *v){
        if(step < 4703) return;
        double hi=0; int count=0, first=-1, last=-1;
        for(int k=0;k<v->GetDimension();k++){
          double value=v->Get(k);
          if(!std::isfinite(value)){
            if(!count) first=k;
            count++;last=k;
          }else if(std::fabs(value)>hi)hi=std::fabs(value);
        }
        if(step==4703||count)std::fprintf(stderr,"CHECK %ld iter=%d %s bad %d range %d..%d peak %.6g\n",step,iter,stage,count,first,last,hi);
      };
      audit("solution",currentSolution);audit("rhsPre",rhs);
'''
CAPTURE = r'''  if(trackfactor){
    FILE* trace=std::fopen("linear.csv","w");
    for(long j=0;j<numberOfEquations;j++){
      std::fprintf(trace,"%ld,%ld,%.17g,%.17g\n",j,j,KD[j],F[j]);
      for(long k=position[j];k<position[j+1];k++){
       long i=j+k-position[j+1];
       std::fprintf(trace,"%ld,%ld,%.17g,%.17g\n",i,j,KU[k],KL[k]);
      }
    }
    std::fclose(trace);
  }
'''


def instrument(directory, mode, name):
    original = (directory/name).read_bytes().replace(b"\r\n", b"\n")
    if sha256(original).hexdigest() != INPUTS[name]:
        raise ValueError("unreviewed original "+name)
    lines = original.decode("latin1").splitlines(keepends=True)

    def before(line, content):
        lines[line-1] = content+lines[line-1]

    if name == FLOW:
        before(32, "extern bool trackfactor;\n")
        before(1857, AUDIT)
        before(1876, '      audit("rhsPost",rhs);\n')
        before(1907, '      trackfactor = step==4703 && iter==0;\n')
        before(1909, '      audit("increment",increment);\n')
    elif mode == "trace":
        before(66, "bool trackfactor=false;\n")
        lines[79] = (CAPTURE+"  int decomposed="+lines[79].lstrip() +
                     '  if(trackfactor || !decomposed)std::fprintf(stderr,'
                     '"DECOMPOSITION status=%d threshold=%.17g\\n",decomposed,EPSILON);\n')
        before(239, '      std::fprintf(stderr,"REJECT PIVOT %ld val=%.17g eps=%.17g\\n",it,KD[it],eps);\n')
    elif mode == "guard":
        lines[79] = ('  if('+lines[79].strip().removesuffix(";")+'==0){\n'
                     '    std::fprintf(stderr,"factorization failed\\n"); std::abort();\n  }\n')
        lines[237] = lines[237].replace("fabs(", "!std::isfinite(KD[it]) || fabs(")
    result = "".join(lines).encode("latin1")
    if sha256(result).hexdigest() != OUTPUTS[mode, name]:
        raise ValueError("instrumentation mismatch "+name)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="Upstream Code/Source")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    changed = {(m, f): instrument(args.source, m, f) for m, f in OUTPUTS}
    args.out.mkdir(parents=True)
    for (mode, name), data in changed.items():
        root = args.out/mode
        root.mkdir(exist_ok=True)
        with (root/name).open("xb") as f:
            f.write(data)
        print(mode, name, sha256(data).hexdigest())


if __name__ == "__main__":
    main()
