"""Turn answers into rates. A pair without an answer is always counted, never dropped quietly."""
import math

import numpy as np

ANSWERS = ("flag", "clear", "none")


def ratio(a, b):
    return a/b if b else None


def wilson(hits, total, z=1.96):
    if not total:
        return None
    p = hits/total
    middle = (p+z*z/(2*total))/(1+z*z/total)
    half = z*math.sqrt(p*(1-p)/total+z*z/(4*total*total))/(1+z*z/total)
    return [max(0.0, middle-half), min(1.0, middle+half)]


def rates(rows):
    """Rates over answered pairs, plus the share of all pairs handled correctly."""
    def n(truth, answer):
        return sum(r["truth"] == truth and r["answer"] == answer for r in rows)

    tp, fn, lost = (n("changed", a) for a in ANSWERS)
    fp, tn, held = (n("acceptable", a) for a in ANSWERS)
    judged = tp+fn+lost+fp+tn+held
    precision, recall = ratio(tp, tp+fp), ratio(tp, tp+fn)
    return dict(counts=dict(caught=tp, missed=fn, changed_no_answer=lost, false_alarm=fp, cleared=tn,
                            acceptable_no_answer=held),
                precision=precision, recall=recall,
                f1=ratio(2*tp, 2*tp+fp+fn),
                false_negative_rate=ratio(fn, tp+fn), false_positive_rate=ratio(fp, fp+tn),
                inconclusive_rate=ratio(lost+held, judged),
                caught_of_all_changed=ratio(tp, tp+fn+lost), cleared_of_all_acceptable=ratio(tn, fp+tn+held))


def interval(rows, name, repeats=1000):
    """95% range that resamples products, because pairs from one product are not independent.

    Resampling gives a range of zero width at 0% and 100%. There, use a Wilson range
    with the number of products as the sample size, which is deliberately cautious.
    """
    value = rates(rows)[name]
    if value is None:
        return None
    groups = {}
    for r in rows:
        groups.setdefault(r["product"], []).append(r)
    groups = list(groups.values())
    if value in (0, 1):
        return wilson(round(value*len(groups)), len(groups))
    pick = np.random.default_rng(1)
    found = [rates([r for i in pick.integers(len(groups), size=len(groups)) for r in groups[i]])[name]
             for _ in range(repeats)]
    return [float(v) for v in np.percentile([v for v in found if v is not None], [2.5, 97.5])]


MAIN = ("precision", "recall", "f1", "false_negative_rate", "false_positive_rate", "inconclusive_rate",
        "caught_of_all_changed", "cleared_of_all_acceptable")


def by_category(rows):
    out = {}
    for name in dict.fromkeys(r["category"] for r in rows):
        part = [r for r in rows if r["category"] == name]
        out[name] = dict(truth=part[0]["truth"], pairs=len(part),
                         **{a: sum(r["answer"] == a for r in part) for a in ANSWERS})
    return out


def summarise(rows):
    judged = [r for r in rows if r["truth"] != "unjudgeable"]
    hard = [r for r in rows if r["truth"] == "unjudgeable"]
    seconds = [r["seconds"] for r in rows]
    result = rates(judged)
    return dict(pairs=len(rows), products=len({r["product"] for r in rows}), **result,
                intervals={k: interval(judged, k) for k in MAIN},
                unjudgeable=dict(pairs=len(hard), correctly_unanswered=ratio(sum(r["answer"] == "none" for r in hard), len(hard))),
                seconds=dict(median=float(np.median(seconds)), p95=float(np.percentile(seconds, 95))),
                by_category=by_category(rows),
                by_family={f: rates([r for r in judged if r["family"] == f]) for f in dict.fromkeys(r["family"] for r in judged)},
                by_setting={s: rates([r for r in judged if r["truth"] == "changed" and r["setting"] == s])["counts"]
                            for s in ("background", "combined")})


def position_error(found, true, size=480, radius=.6):
    """Largest distance in pixels between where two transforms put points on the product.

    Use this to test alignment. On a ring of identical stones a turn by one stone looks
    almost perfect, so image similarity alone cannot reveal the mistake.
    """
    t = np.linspace(0, 2*np.pi, 12, endpoint=False)
    points = np.stack([size/2*(1+radius*np.cos(t)), size/2*(1+radius*np.sin(t)), np.ones_like(t)])

    def put(m):
        q = np.asarray(m) @ points
        return q[:2]/q[2]

    return float(np.linalg.norm(put(found)-put(true), axis=0).max())
