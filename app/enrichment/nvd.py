# MRPS-IoT Agent · Trabajo Fin de Estudios del Grado en Ingeniería Informática (UNIR)
# Autora: Margarita Fernández García · Licencia MIT (ver LICENSE)
"""Consulta de vulnerabilidades en la National Vulnerability Database (API 2.0 del NIST).

La búsqueda se hace por texto (fabricante y modelo), por lo que puede devolver productos
de nombre parecido; es evidencia para el criterio CS4, nunca una puntuación automática.
"""
# httpx: cliente HTTP para consultar la API pública de la NVD.
import httpx
# NVD_API_KEY (opcional) permite más consultas; USER_AGENT identifica a la aplicación.
from ..config import NVD_API_KEY, USER_AGENT
NVD_CVE_API='https://services.nvd.nist.gov/rest/json/cves/2.0'
async def search_cves(keyword,limit=20):
    """Primeras coincidencias (máximo 20) para mostrarlas en el panel."""
    keyword=keyword.strip()
    if len(keyword)<3: return []
    headers={'User-Agent':USER_AGENT}
    if NVD_API_KEY: headers['apiKey']=NVD_API_KEY
    async with httpx.AsyncClient(timeout=20,headers=headers) as client:
        r=await client.get(NVD_CVE_API,params={'keywordSearch':keyword,'resultsPerPage':min(limit,20)}); r.raise_for_status(); payload=r.json()
    out=[]
    for item in payload.get('vulnerabilities',[]):
        cve=item.get('cve',{}); descriptions=cve.get('descriptions',[]); desc=next((d.get('value') for d in descriptions if d.get('lang')=='en'),None)
        out.append({'id':cve.get('id'),'published':cve.get('published'),'last_modified':cve.get('lastModified'),'description':desc})
    return out


def _parse(payload):
    """Extrae de la respuesta de la NVD el identificador CVE, las fechas y la descripción en inglés."""
    out=[]
    for item in payload.get('vulnerabilities',[]):
        cve=item.get('cve',{}); descriptions=cve.get('descriptions',[]); desc=next((d.get('value') for d in descriptions if d.get('lang')=='en'),None)
        out.append({'id':cve.get('id'),'published':cve.get('published'),'last_modified':cve.get('lastModified'),'description':desc})
    return out


async def search_all_cves(keyword, max_results=2000):
    """Todas las coincidencias (hasta max_results) para la vigilancia de vulnerabilidades nuevas.

    La NVD devuelve como máximo 2000 resultados por página; se pagina con startIndex.
    """
    keyword=keyword.strip()
    if len(keyword)<3: return []
    headers={'User-Agent':USER_AGENT}
    if NVD_API_KEY: headers['apiKey']=NVD_API_KEY
    out=[]; start=0
    async with httpx.AsyncClient(timeout=30,headers=headers) as client:
        while start < max_results:
            r=await client.get(NVD_CVE_API,params={'keywordSearch':keyword,'resultsPerPage':min(2000,max_results-start),'startIndex':start}); r.raise_for_status(); payload=r.json()
            page=_parse(payload); out+=page
            start+=len(page)
            if not page or start>=payload.get('totalResults',0): break
    return out
