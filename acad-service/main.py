from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import List
import psycopg2             
from psycopg2.extras import RealDictCursor
import os
from contextlib import contextmanager

app = FastAPI(title="Academic Service", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

DB_CONFIG = {
    'host': os.getenv('DB_HOST', 'acad-db'),
    'port': os.getenv('DB_PORT', '5432'),
    'database': os.getenv('DB_NAME', 'db_kelas'),
    'user': os.getenv('DB_USER', 'root'),
    'password': os.getenv('DB_PASSWORD', 'root')
}

class MataKuliahInput(BaseModel):
    nama_mk: str
    sks: int = Field(gt=0, description="Jumlah SKS")
    nilai_huruf: str = Field(pattern="^[A-E]$", description="Nilai Huruf (A, B, C, D, E)")

class HitungIPSRequest(BaseModel):
    nama_mahasiswa: str
    daftar_nilai: List[MataKuliahInput]

@contextmanager
def get_db_connection():
    conn = None
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        yield conn
    except Exception as err:
        print(f"Error connecting to database: {err}")
        raise HTTPException(status_code=500, detail="Database connection error")
    finally:
        if conn:
            conn.close()

@app.get("/")
def read_root():
    return {"message": "Academic Service is Running (PostgreSQL Version)"}

@app.get("/health")
def health_check():
    return {"status": "healthy", "service": "acad-service"}

@app.post("/api/acad/calculate-ips")
async def calculate_ips(data: HitungIPSRequest):
    total_sks = 0
    total_bobot = 0
    bobot_nilai = {'A': 4.0, 'B': 3.0, 'C': 2.0, 'D': 1.0, 'E': 0.0}
    details = []

    for mk in data.daftar_nilai:
        nilai_angka = bobot_nilai.get(mk.nilai_huruf.upper(), 0.0)
        poin = nilai_angka * mk.sks
        total_sks += mk.sks
        total_bobot += poin
        details.append({
            "matkul": mk.nama_mk,
            "sks": mk.sks,
            "nilai": mk.nilai_huruf,
            "bobot": nilai_angka
        })

    ips = 0.0
    if total_sks > 0:
        ips = round(total_bobot / total_sks, 2)

    return {
        "nama": data.nama_mahasiswa,
        "total_sks": total_sks,
        "ips": ips,
        "status": "Cumlaude" if ips > 3.5 else "Lulus",
        "detail_transkrip": details
    }

@app.get("/api/acad/ips/{nim}")
def get_ips_by_nim(nim: str):
    try:
        with get_db_connection() as conn:
            cur = conn.cursor(cursor_factory=RealDictCursor)
            
            cur.execute("SELECT nama, jurusan FROM mahasiswa WHERE nim = %s", (nim,))
            mahasiswa = cur.fetchone()
            
            if not mahasiswa:
                raise HTTPException(status_code=404, detail="Mahasiswa tidak ditemukan")

            query_nilai = """
                SELECT 
                    mk.nama_mk, 
                    mk.sks, 
                    k.nilai,
                    bn.bobot
                FROM krs k
                JOIN mata_kuliah mk ON k.kode_mk = mk.kode_mk
                JOIN bobot_nilai bn ON k.nilai = bn.nilai
                WHERE k.nim = %s
            """
            cur.execute(query_nilai, (nim,))
            transkrip = cur.fetchall()

            total_sks = 0
            total_bobot = 0
            detail_nilai = []

            for item in transkrip:
                poin = item['sks'] * item['bobot']
                total_sks += item['sks']
                total_bobot += poin
                
                detail_nilai.append({
                    "matkul": item['nama_mk'],
                    "sks": item['sks'],
                    "nilai": item['nilai'],
                    "bobot": item['bobot']
                })

            ips = 0.0
            if total_sks > 0:
                ips = round(total_bobot / total_sks, 2)

            return {
                "nim": nim,
                "nama": mahasiswa['nama'],
                "jurusan": mahasiswa['jurusan'],
                "total_sks": total_sks,
                "ips": ips,
                "status_akademik": "Cumlaude" if ips > 3.5 else "Baik",
                "transkrip": detail_nilai
            }
            
    except HTTPException as http_ex:
        raise http_ex
    except Exception as e:
        print(f"Error: {e}")
        raise HTTPException(status_code=500, detail="Terjadi kesalahan server")

@app.get("/api/acad/test-db")
def test_db():
    try:
        with get_db_connection() as conn:
            cur = conn.cursor()
            cur.execute('SELECT version()')
            db_version = cur.fetchone()
            return {"status": "Database Connected!", "db_info": db_version}
    except Exception as e:
        return {"status": "Database Error", "error": str(e)}