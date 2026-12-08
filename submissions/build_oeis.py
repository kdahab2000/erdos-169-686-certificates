"""Deterministic offline drafts. No submission, network or novelty claim."""
from functools import cache
from pathlib import Path
import json
import ast
import sys

ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0,str(ROOT))

SECTIONS=('NAME','DATA','OFFSET','COMMENTS','FORMULA','EXAMPLE','PROG','CROSSREFS','KEYWORD','AUTHOR')


@cache
def _tr_all(c, g):
    out=[]
    for d in range(5):
        u=tuple(x+g+j*d for j,x in enumerate(c,1))
        if all(v%5<4 for v in u):
            out.append((tuple(v//5 for v in u),sum(1<<j for j,v in enumerate(u) if v%5)))
    return tuple(out)


@cache
def _ok_tail(S):
    seen={(c,0) for c in S}
    while new:={(c2,m|b) for c,m in seen for c2,b in _tr_all(c,0)}-seen:
        seen|=new
    return ((0,0,0,0),15) not in seen


@cache
def _count_dfa(r,S,o=False):
    if r==0:
        return int(o and _ok_tail(S))
    return sum(_count_dfa(r-1,frozenset(c2 for c in S for c2,_ in _tr_all(c,g)),o or g==4) for g in range(5))


def tail_compat_count(n):
    return _count_dfa(n,frozenset({(0,0,0,0)}))


def rational_program(k,part,n=12):
    return f'''(Python)
from fractions import Fraction
def terms(n, k={k}):
    result = []
    for N in range(1, n+1):
        best = Fraction(0)
        suffix = [Fraction(0)]*(N+2)
        for v in range(N, 0, -1):
            suffix[v] = suffix[v+1]+Fraction(1, v)
        def search(v, chosen, score):
            nonlocal best
            if score+suffix[v] <= best:
                return
            if v > N:
                best = max(best, score)
                return
            if not any(all(v-j*d in chosen for j in range(1, k))
                       for d in range(1, (v-1)//(k-1)+1)):
                search(v+1, chosen | {{v}}, score+Fraction(1, v))
            search(v+1, chosen, score)
        search(1, set(), Fraction(0))
        result.append(best.{"numerator" if part=="num" else "denominator"})
    return result
print(terms({n}))'''


def tail_program(limit=26):
    return f'''(Python)
from functools import cache
def tr(c, g):
    for d in range(5):
        u = tuple(x+g+j*d for j, x in enumerate(c, 1))
        if all(v%5 < 4 for v in u):
            yield tuple(v//5 for v in u), sum(1<<j for j, v in enumerate(u) if v%5)
@cache
def ok(S):
    seen = {{(c, 0) for c in S}}
    while new := {{(c2, m|b) for c, m in seen for c2, b in tr(c, 0)}} - seen:
        seen |= new
    return ((0, 0, 0, 0), 15) not in seen
@cache
def f(r, S, o=False):
    return int(o and ok(S)) if r == 0 else sum(
        f(r-1, frozenset(c2 for c in S for c2, _ in tr(c, g)), o or g == 4) for g in range(5))
def a(n): return f(n, frozenset({{(0, 0, 0, 0)}}))
print([a(n) for n in range(1, {limit+1})])'''


def render(fields):
    return '\n\n'.join(key+'\n'+fields[key] for key in SECTIONS if key in fields)+'\n'


def certified_tables():
    """Build contiguous rows exclusively from manifest-backed replayed prefixes."""
    from verifiers.standalone_verify import load_strict,verify_prefix,digest_run,resolve_digest
    entries=[]
    for name in ('MANIFEST.json','MANIFEST_DEEP.json'):
        path=ROOT/'certificates'/name
        if path.exists(): entries.extend(load_strict(path)['certificates'])
    rows={k:{} for k in range(3,7)}
    with digest_run(ROOT/'certificates'):
        for entry in entries:
            certificate_path=(ROOT/'certificates'/entry['path']).resolve()
            certificate_path.relative_to((ROOT/'certificates').resolve())
            cert=load_strict(certificate_path)
            if cert.get('schema')!='erd169.prefix_opt.v1':continue
            # Bind the operational manifest entry as well as its reference digests.
            from verifiers.standalone_verify import verify_entry
            if not verify_entry(entry,ROOT/'certificates')['valid']:
                raise ValueError('invalid OEIS prefix certificate')
            witness=resolve_digest(cert['witness_sha256'],ROOT/'certificates')
            k=int(cert['k']); n=int(cert['N'])
            row={'N':str(n),'value':witness['score'],'members':witness['members']}
            if n in rows[k] and rows[k][n]!=row:raise ValueError('conflicting certified row')
            rows[k][n]=row
    tables=[]
    for k,data in rows.items():
        if sorted(data)!=list(range(1,max(data)+1)):raise ValueError('noncontiguous certified table')
        tables.append({'k':str(k),'rows':[data[n] for n in sorted(data)]})
    return tables


def bfile_eligible(row_count, endpoint):
    return row_count >= endpoint+20


def write_bfile(path, sequence, endpoint):
    if bfile_eligible(len(sequence),endpoint):
        path.write_text(''.join(f'{i} {a}\n' for i,a in enumerate(sequence,1)))
    elif path.exists():
        path.unlink()


def build():
    out=ROOT/'submissions/oeis'
    out.mkdir(parents=True,exist_ok=True)
    tables=certified_tables()
    author='_Khaled Aboeldahab_, Nov 24 2026'
    for L in range(1,10):
        p=ROOT/f'benchmarks/head_candidates_L{L}.json'
        if p.exists():
            scan=json.loads(p.read_text())
            if scan['complete'] and len(scan['tail_compatible'])!=tail_compat_count(L):
                raise ValueError(f'tail DFA mismatch at n={L}')
    counts=[]
    for n in range(1,40):
        cand=counts+[str(tail_compat_count(n))]
        if len(', '.join(cand))<=260:
            counts=cand
        else:
            break
    fields=dict(NAME='Number of positive integers m <= 5^n outside 1 + K_5 that create no 5-term arithmetic progression with m as first term and four terms in the tail {1+x: x >= 5^n, all base-5 digits of x in {0,1,2,3}}.',
                DATA=', '.join(counts),OFFSET='1,6',
                COMMENTS='K_5 consists of nonnegative integers whose base-5 digits are in {0,1,2,3}. The determinized base-5 carry automaton has 21 reachable states, yielding the rational generating function and order-8 linear recurrence below. Tail compatibility does not mean that m can be added without head removals; for n=6..9, exact rational dual certificates prove that no subset of these candidates yields a positive net reciprocal-sum gain when the tail >= 1 + 5^n is held fixed.',
                FORMULA='G.f.: 2*x^6*(1 - x) / ((1 - 4*x)*(1 - 5*x)*(1 - 6*x + 6*x^2 + 7*x^3 + 5*x^4 - 2*x^5 - 2*x^6)).\na(n) = 15*a(n-1) - 80*a(n-2) + 167*a(n-3) - 62*a(n-4) - 93*a(n-5) - 116*a(n-6) + 22*a(n-7) + 40*a(n-8) for n >= 9.',
                EXAMPLE='For n=6, the two values of m are 3380 and 8340.',PROG=tail_program(len(counts)),
                CROSSREFS='Cf. A402683 (g_3 numerators), A402684 (g_3 denominators).',KEYWORD='nonn',AUTHOR=author)
    (out/'batch1_seq1_tail_compat_base5.txt').write_text(render(fields))
    if (out/'b_tail_compat_base5.txt').exists():
        (out/'b_tail_compat_base5.txt').unlink()
    for table in tables:
        k=int(table['k']); rows=table['rows']
        values={part:[r['value'][part] for r in rows] for part in ('num','den')}
        endpoint=0
        for n in range(1,len(rows)+1):
            if all(len(', '.join(v[:n]))<=260 for v in values.values()):
                endpoint=n
            else:
                break
        for part in ('num','den'):
            label='Numerator' if part=='num' else 'Denominator'
            partner='denominators' if part=='num' else 'numerators'
            prefix=f'batch1_seq{2 if part=="num" else 3}_g3_{"numerators" if part=="num" else "denominators"}' if k==3 else f'batch2_g{k}_{part}'
            bname=f'b_g3_{"numerators" if part=="num" else "denominators"}.txt' if k==3 else f'b_g{k}_{part}.txt'
            sequence=values[part]
            first_large=next((i for i,v in enumerate(sequence,1) if int(v)>1),1)
            comments=f'g_{k}(n) is the maximum of Sum_{{k in S}} 1/k over all {k}-term arithmetic-progression-free subsets S of {{1,...,n}}. Fractions are reduced. All {len(rows)} terms are backed by finite optimization proof replays.'
            if bfile_eligible(len(rows),endpoint):
                comments+=f' The b-file contains all {len(rows)} certified terms.'
            if k==3:
                comments+=' The greedy sequence first differs from the optimum at n=9 (143/72 versus 39/20), agrees for 10 <= n <= 23, and differs again at n=24 (6059/2640 versus 45831/20020).'
            fields=dict(NAME=f'{label} of g_{k}(n), the maximum reciprocal sum of a {k}-term arithmetic-progression-free subset of {{1,...,n}}.',DATA=', '.join(sequence[:endpoint]),OFFSET=f'1,{first_large}',COMMENTS=comments,EXAMPLE=f'For n=1, g_{k}(1)=1, so a(1)=1.',PROG=rational_program(k,part,12),CROSSREFS=(f'Cf. {"A402684" if part=="num" else "A402683"} ({partner}), A402682.' if k==3 else f'Cf. A402682, A402683, A402684; companion {partner} sequence for g_{k}(n).'),KEYWORD='nonn,frac',AUTHOR=author)
            (out/(prefix+'.txt')).write_text(render(fields))
            write_bfile(out/bname, sequence, endpoint)


if __name__=='__main__':
    build()
