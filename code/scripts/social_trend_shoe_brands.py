"""Issue #11: social-media-trend idea. Specialist/'run-club' running brands (Hoka, On, Brooks, ASICS,
Saucony, Altra, Salomon, Mizuno) vs legacy lifestyle brands (Nike, Adidas, NB, UA, Puma, Reebok) in SHOES purchases;
do wearable adopters shift toward specialist brands? Exploratory. Run in container from /home/repo-intro."""
import numpy as np, pandas as pd, matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
import statsmodels.api as sm
I, O = "build/interm/", "analysis/outputs/"
a = pd.read_pickle(I + "purchases_flagged.pkl")
a = a[a.month <= pd.Period("2023-03", "M")].copy()
t = a.Title.fillna("").str.lower()
SPEC = r"hoka|\bon (?:cloud|running)|brooks|asics|saucony|altra|salomon|mizuno"
LEG = r"nike|adidas|new balance|under armour|puma|reebok"
a["shoe"] = a.Category.fillna("").eq("SHOES")
a["spec"] = a.shoe & t.str.contains(SPEC); a["leg"] = a.shoe & t.str.contains(LEG) & ~a.spec
a["hokaon"] = a.shoe & t.str.contains(r"hoka|\bon (?:cloud|running)")
a["half"] = a.month.dt.year + (a.month.dt.month > 6) * 0.5

class _R:  # tiny wrapper mimicking coef()/se()
    def __init__(s, r): s.r = r
    def coef(s): return s.r.params
    def se(s): return s.r.bse
def twfe(df, o, xs):
    """Balanced within cohort (same quarters for every uc), so two-way demeaning within cohort is exact."""
    d = df[[o] + xs + ["uc", "qc", "c", "uid"]].copy()
    for v in [o] + xs:
        d[v] = d[v] - d.groupby("uc")[v].transform("mean") - d.groupby("qc")[v].transform("mean") + d.groupby("c")[v].transform("mean")
    r = sm.OLS(d[o], d[xs]).fit(cov_type="cluster", cov_kwds={"groups": pd.factorize(d.uid)[0]})
    return _R(r)
# ---- Fig 1: calendar trend of brand mix (share of brand-identified shoe purchases)
s = a[a.shoe & (a.spec | a.leg) & (a.month < pd.Period("2023-01", "M"))]
h = s.groupby("half").agg(n=("spec", "size"), spec=("spec", "mean"), hokaon=("hokaon", "mean"))
h.to_csv(O + "social_brand_share_halfyear.csv")
fig, ax = plt.subplots(figsize=(6, 3.6))
ax.plot(h.index, h.spec, "o-", c="#1f77b4", label="Specialist brands (share)")
ax.plot(h.index, h.hokaon, "s-", c="#d62728", label="Hoka + On (share)")
ax.set_xlabel("Half-year"); ax.set_ylabel("Share of brand-identified shoe purchases"); ax.legend(frameon=False); ax.grid(alpha=.3)
fig.tight_layout(); fig.savefig(O + "social_brand_share.png", dpi=200)
# ---- user-quarter panel, balanced 2018Q1-2022Q4
a["q"] = a.month.dt.year * 4 + (a.month.dt.month - 1) // 3
Q0, Q1 = 2018 * 4, 2022 * 4 + 3
w = a.groupby("uid").month.agg(first="min", last="max")
bal = w[(w["first"] <= pd.Period("2018-03", "M")) & (w["last"] >= pd.Period("2022-12", "M"))].index
a = a[a.uid.isin(bal) & a.q.between(Q0, Q1)]
g = a[a.wear_clean].groupby("uid").q.min()
y = a.groupby(["uid", "q"])[["spec", "leg", "shoe", "run_shoe"]].max().astype(int)
y = y.reindex(pd.MultiIndex.from_product([bal, range(Q0, Q1 + 1)], names=["uid", "q"]), fill_value=0).reset_index()
y["g"] = y.uid.map(g)
L = 6
rows = []
for gq in sorted(g[g.between(Q0 + L, Q1 - L)].unique()):
    tr = g[g == gq].index
    d = y[(y.uid.isin(tr) | y.g.isna()) & y.q.between(gq - L, gq + L)].copy()
    d["c"] = gq; d["e"] = d.q - gq; d["tr"] = d.uid.isin(tr).astype(int); rows.append(d)
S = pd.concat(rows); S["uc"] = S.uid.astype(str) + "_" + S.c.astype(str); S["qc"] = S.q.astype(str) + "_" + S.c.astype(str)
S["era"] = np.where(S.c >= 2021 * 4, "2021+", "2018-20")
print("adopters", S[S.tr == 1].uid.nunique(), "controls", S[S.tr == 0].uid.nunique())
out = []
for o in ["spec", "leg", "shoe", "run_shoe"]:
    S["post_tr"] = ((S.e >= 0) & (S.tr == 1)).astype(int)
    for lab, sub in [("all", S), ("2018-20", S[S.era == "2018-20"]), ("2021+", S[S.era == "2021+"])]:
        m = twfe(sub, o, ["post_tr"])
        out.append(dict(outcome=o, sample=lab, att=m.coef()["post_tr"], se=m.se()["post_tr"], n_adopt=sub[sub.tr == 1].uid.nunique(),
                        base=sub[(sub.tr == 1) & (sub.e < 0)][o].mean()))
    # event study (all)
    for k in range(-L, L + 1):
        S[f"d{k}"] = ((S.e == k) & (S.tr == 1)).astype(int)
    m = twfe(S, o, [f"d{k}" for k in range(-L, L + 1) if k != -1])
    for k in range(-L, L + 1):
        if k != -1: out.append(dict(outcome=o, sample="es", e=k, att=m.coef()[f"d{k}"], se=m.se()[f"d{k}"]))
R = pd.DataFrame(out); R.to_csv(O + "social_brand_did.csv", index=False)
print(R[R["sample"] != "es"].round(4).to_string())
fig, axs = plt.subplots(1, 3, figsize=(10, 3.2), sharex=True)
for ax, o, ti in zip(axs, ["spec", "leg", "shoe"], ["Specialist-brand shoe", "Legacy-brand shoe", "Any shoe (placebo-ish)"]):
    r = R[(R.outcome == o) & (R["sample"] == "es")].sort_values("e")
    r = pd.concat([r, pd.DataFrame(dict(e=[-1], att=[0.], se=[0.]))]).sort_values("e")
    ax.errorbar(r.e, r.att, 1.96 * r.se, fmt="o-", ms=3, c="#1f77b4", capsize=2); ax.axhline(0, c="k", lw=.6); ax.axvline(-.5, c="gray", ls=":")
    ax.set_title(ti, fontsize=9); ax.set_xlabel("Quarters since adoption")
axs[0].set_ylabel("Adopter - control (prob.)"); fig.tight_layout(); fig.savefig(O + "social_brand_es.png", dpi=200)
# table fragment
T = R[R["sample"] != "es"]; nm = {"spec": "Specialist-brand shoe", "leg": "Legacy-brand shoe", "shoe": "Any shoe", "run_shoe": "Running shoe (flag)"}
lines = []
for o in nm:
    c = []
    for lab in ["all", "2018-20", "2021+"]:
        r = T[(T.outcome == o) & (T["sample"] == lab)].iloc[0]; c.append(f"{r.att:+.3f} ({r.se:.3f})")
    b = T[(T.outcome == o) & (T["sample"] == "all")].iloc[0].base
    lines.append(f"{nm[o]} & {b:.3f} & " + " & ".join(c) + r" \\")
hdr = "\\begin{tabular}{lcccc}\n\\toprule\nOutcome & Adopter pre-mean & All adopters & Adopted 2018--20 & Adopted 2021+ \\\\\n\\midrule\n"
open(O + "social_brand_tab.tex", "w").write(hdr + "\n".join(lines) + "\n\\bottomrule\n\\end{tabular}\n")
