"""Kombons ben visar bock när benet redan gått in och kryss när det gått emot (2026-12-18)."""
from felodds import dashboard
from csshjalp import DATOR, MOBIL, css  # noqa: F401


def test_ben_far_bock_och_kryss():
    kalla = open(dashboard.__file__, encoding="utf-8").read()
    assert "function benIkon(k,lage)" in kalla
    assert "lage==='livein'?'✓':lage==='liveut'?'✕':''" in kalla
    assert "benIkon(k,lage);return lage;}" in kalla
    assert "k.classList.remove('pagar','livein','liveut');benIkon(k,'');" in kalla
    assert css(".pkben.livein .pkikon", "", "background") == "var(--good)"


def test_kombons_puls_traffar_inte_benens_bock():
    # kombon får klassen pagar när ett ben pågår; pricken får bara gälla kortets egen ikon
    assert css("article.pk.pagar>.pkst .pkikon", "", "font-size") == css(".pkben.pagar .pkikon", "", "font-size") == "0"
    assert not css(".pk.pagar .pkikon")
