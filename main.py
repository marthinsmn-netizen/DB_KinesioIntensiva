import gspread
from oauth2client.service_account import ServiceAccountCredentials
from Bio import Entrez
from datetime import datetime, timedelta
import os
import json

# --- CONFIGURACIÓN ---
# Tu correo real para que NCBI sepa quien hace la consulta (Buenas prácticas)
Entrez.email = "tu_email@ejemplo.com" 
NOMBRE_HOJA_GOOGLE = "DB_KinesioIntensiva"
NOMBRE_PESTANA_PUBMED = "Feed_PubMed"

def buscar_pubmed():
    print("🔍 Buscando en PubMed...")
    
    # 1. Definir rango (últimos 15 días)
    hoy = datetime.now()
    hace_15_dias = hoy - timedelta(days=15)
    fecha_query = f"{hace_15_dias.strftime('%Y/%m/%d')}:{hoy.strftime('%Y/%m/%d')}[pdat]"
    
    # 2. Query de búsqueda (MeSH + Keywords)
    # Busca "Respiración Artificial" O "Ventilación Mecánica" Y términos de Asincronía
    term = f'(("Respiration, Artificial"[Mesh] OR "Ventilators, Mechanical"[Mesh]) AND ("Asynchrony"[Title/Abstract] OR "Patient-Ventilator Interaction"[Mesh])) AND {fecha_query}'
    
    try:
        # Buscar IDs
        handle = Entrez.esearch(db="pubmed", term=term, retmax=5) # Traemos max 5 para no saturar
        record = Entrez.read(handle)
        id_list = record["IdList"]
        
        if not id_list:
            print("No se encontraron nuevos papers en estos 15 días.")
            return []

        # Obtener detalles
        handle = Entrez.efetch(db="pubmed", id=id_list, retmode="xml")
        papers = Entrez.read(handle)
        
        resultados = []
        for paper in papers['PubmedArticle']:
            try:
                citation = paper['MedlineCitation']
                articulo = citation['Article']
                
                pmid = str(citation['PMID'])
                titulo = articulo['ArticleTitle']
                
                # Intentar sacar autores (toma el primero + et al)
                if 'AuthorList' in articulo and len(articulo['AuthorList']) > 0:
                    primer_autor = articulo['AuthorList'][0].get('LastName', 'Autor')
                    autores = f"{primer_autor} et al."
                else:
                    autores = "Desconocido"

                # Fecha de publicación
                fecha = articulo['Journal']['JournalIssue']['PubDate'].get('Year', str(hoy.year))
                
                link = f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"
                
                # Abstract (a veces no tienen, manejamos el error)
                abstract = "Sin abstract disponible."
                if 'Abstract' in articulo and 'AbstractText' in articulo['Abstract']:
                    abstract_list = articulo['Abstract']['AbstractText']
                    abstract = " ".join(abstract_list) if isinstance(abstract_list, list) else str(abstract_list)
                    abstract = abstract[:200] + "..." # Recortamos para que no sea gigante

                resultados.append([titulo, autores, fecha, link, abstract, pmid])
                
            except Exception as e:
                print(f"Error procesando un paper: {e}")
                continue
                
        return resultados

    except Exception as e:
        print(f"Error conectando con PubMed: {e}")
        return []

def actualizar_google_sheets(nuevos_papers):
    if not nuevos_papers:
        return

    print("📝 Conectando con Google Sheets...")
    
    # Autenticación usando variables de entorno (para GitHub Actions) o archivo local
    # Aquí asumimos que el JSON de credenciales está cargado en una variable de entorno
    creds_json = os.environ.get("GDRIVE_API_CREDENTIALS")
    
    # Si lo corres localmente para probar, descomenta estas lineas y usa tu archivo:
    # scope = ["https://spreadsheets.google.com/feeds", "https://www.googleapis.com/auth/drive"]
    # creds = ServiceAccountCredentials.from_json_keyfile_name("credentials.json", scope)
    
    # Configuración para la nube (GitHub Actions):
    creds_dict = json.loads(creds_json)
    scope = ["https://spreadsheets.google.com/feeds", "https://www.googleapis.com/auth/drive"]
    creds = ServiceAccountCredentials.from_json_keyfile_dict(creds_dict, scope)
    
    client = gspread.authorize(creds)
    sheet = client.open(NOMBRE_HOJA_GOOGLE).worksheet(NOMBRE_PESTANA_PUBMED)
    
    # Obtener PMIDs existentes para no duplicar
    pmids_existentes = sheet.col_values(6) # Asumimos que PMID está en la columna 6 (F)
    
    filas_a_agregar = []
    for paper in nuevos_papers:
        pmid_actual = paper[5]
        if pmid_actual not in pmids_existentes:
            filas_a_agregar.append(paper)
    
    if filas_a_agregar:
        # Insertar al principio (después del encabezado) para que lo nuevo salga arriba
        for fila in reversed(filas_a_agregar):
            sheet.insert_row(fila, 2)
        print(f"✅ Se agregaron {len(filas_a_agregar)} nuevos papers.")
    else:
        print("📭 Los papers encontrados ya estaban en la base de datos.")

if __name__ == "__main__":
    papers = buscar_pubmed()
    if papers:
        actualizar_google_sheets(papers)
