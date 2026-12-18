"""Kombons ben visar bock när benet redan gått in och kryss när det gått emot (2026-12-18)."""
from felodds import dashboard


def test_ben_far_bock_och_kryss():
    kalla = open(dashboard.__file__, encoding="utf-8").read()
    assert "function benIkon(k,lage)" in kalla
    assert "lage==='livein'?'✓':lage==='liveut'?'✕':''" in kalla
    assert "benIkon(k,lage);return lage;}" in kalla
    assert "k.classList.remove('pagar','livein','liveut');benIkon(k,'');" in kalla
    assert ".pkben.livein .pkikon{color:var(--good-text)}" in kalla


def test_kombons_puls_traffar_inte_benens_bock():
    # kombon får klassen pagar när ett ben pågår; pricken får bara gälla kortets egen ikon
    kalla = open(dashboard.__file__, encoding="utf-8").read()
    assert ".pk.pagar>.pkh .pkikon,.pkben.pagar .pkikon{" in kalla
    assert ".pk.pagar .pkikon," not in kalla
