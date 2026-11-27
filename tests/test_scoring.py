# MRPS-IoT Agent · Trabajo Fin de Estudios del Grado en Ingeniería Informática (UNIR)
# Autora: Margarita Fernández García · Licencia MIT (ver LICENSE)
from app.scoring import evaluate
def test_empty():
    r=evaluate([]); assert r['score_100'] is None and r['evidence_coverage_percent']==0
def test_cf():
    rows=[{'criterion':'CF1','value':'4'},{'criterion':'CF2','value':'2'},{'criterion':'CF3','value':'3'},{'criterion':'CF4','value':'3'}]
    r=evaluate(rows); assert r['dimensions']['CF']['score_0_4']==3.0 and r['dimensions']['CF']['score_100']==75.0
