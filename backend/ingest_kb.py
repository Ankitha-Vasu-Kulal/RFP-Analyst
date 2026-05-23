"""
ingest_kb.py
=============
Run this script once to ingest all KB documents into the knowledge base.

Usage:
    python ingest_kb.py

Make sure the server is running first:
    uvicorn main:app --reload
"""

import requests
import os

API_BASE    = "http://localhost:8000"
DOCS_FOLDER = os.path.join(os.path.dirname(__file__), "kb_documents")

# ── Documents to ingest ───────────────────────────────────────────────────────
# Each entry maps to one document file with its metadata.
# Edit these details to match your actual past projects.

DOCUMENTS = [
    {
        "file":         "01_finacle_scripting_deccan_bank.txt",
        "project_name": "Finacle CBS Scripting and Customisation",
        "client":       "Deccan Cooperative Bank Ltd.",
        "sector":       "banking and financial services",
        "technologies": "Finacle, Finacle native scripting, Oracle PL/SQL, ISO 8583, JSP, C, Java, Jasper Reports",
    },
    {
        "file":         "02_java_fullstack_kvgb_portal.txt",
        "project_name": "Internet Banking Portal — Java Microservices",
        "client":       "Karnataka Vikas Grameena Bank",
        "sector":       "banking and financial services",
        "technologies": "Java, Spring Boot, Angular, Kubernetes, Docker, Kiya.ai, Oracle, REST APIs, GitLab",
    },
    {
        "file":         "03_microservices_modernisation_suvarna_nbfc.txt",
        "project_name": "Legacy to Microservices Application Modernisation",
        "client":       "Suvarna Capital Finance Ltd.",
        "sector":       "banking and financial services",
        "technologies": ".NET Core, C#, Angular, Docker, Kubernetes, SAP API, Oracle, MS SQL, Jenkins, HP Fortify",
    },
    {
        "file":         "04_api_integration_uiux_apcob.txt",
        "project_name": "API Development, Integration and UI/UX Redesign",
        "client":       "Andhra Pradesh State Cooperative Bank",
        "sector":       "banking and financial services",
        "technologies": "Java, Spring Boot, Angular, Flutter, Kiya.ai, REST APIs, Oracle, MySQL, ISO 8583",
    },
    {
        "file":         "05_onsite_resource_deployment_tscab.txt",
        "project_name": "Onsite IT Professional Services — Multi-Skill Resource Deployment",
        "client":       "Telangana State Cooperative Apex Bank",
        "sector":       "banking and financial services",
        "technologies": "Finacle, Java, Spring Boot, .NET Core, Angular, Flutter, Docker, Kubernetes, REST APIs, Oracle",
    },
    {
        "file":         "06_novaspark_company_profile.txt",
        "project_name": "NovaSpark Company Profile and Capability Statement",
        "client":       "NovaSpark Technologies Pvt. Ltd.",
        "sector":       "IT services",
        "technologies": "Finacle, Java, .NET Core, Angular, Flutter, Docker, Kubernetes, SAP, Oracle, CMMI Level 3",
    },
]


# ── Ingest loop ───────────────────────────────────────────────────────────────

def ingest_all():
    print(f"\nIngesting {len(DOCUMENTS)} documents into Knowledge Base...")
    print(f"API: {API_BASE}")
    print(f"Folder: {DOCS_FOLDER}\n")
    print("-" * 60)

    success = 0
    skipped = 0
    failed  = 0

    for doc in DOCUMENTS:
        file_path = os.path.join(DOCS_FOLDER, doc["file"])

        if not os.path.exists(file_path):
            print(f"  ✗ FILE NOT FOUND: {doc['file']}")
            failed += 1
            continue

        try:
            with open(file_path, "rb") as f:
                response = requests.post(
                    f"{API_BASE}/api/kb/ingest",
                    files  = {"file": (doc["file"], f, "text/plain")},
                    data   = {
                        "project_name": doc["project_name"],
                        "client":       doc["client"],
                        "sector":       doc["sector"],
                        "technologies": doc["technologies"],
                    },
                    timeout=60,
                )

            result = response.json()
            status = result.get("status", "unknown")

            if status == "ingested":
                chunks = result.get("chunk_count", 0)
                print(f"  ✓ INGESTED  {doc['file']}")
                print(f"             {doc['project_name']} — {chunks} chunks")
                success += 1

            elif status == "skipped":
                print(f"  ⚠ SKIPPED   {doc['file']} (already in KB)")
                print(f"             Use force=true to re-ingest")
                skipped += 1

            else:
                print(f"  ✗ ERROR     {doc['file']}")
                print(f"             {result.get('reason', 'Unknown error')}")
                failed += 1

        except requests.exceptions.ConnectionError:
            print(f"  ✗ CONNECTION ERROR — is the server running?")
            print(f"    Start with: uvicorn main:app --reload")
            break
        except Exception as e:
            print(f"  ✗ ERROR     {doc['file']}: {e}")
            failed += 1

        print()

    print("-" * 60)
    print(f"Done.  Ingested: {success}  |  Skipped: {skipped}  |  Failed: {failed}")

    if success > 0:
        # Show KB stats after ingestion
        try:
            stats = requests.get(f"{API_BASE}/api/kb/stats", timeout=10).json()
            print(f"\nKB now contains:")
            print(f"  Total documents: {stats.get('total_docs', '?')}")
            print(f"  Total chunks:    {stats.get('total_chunks', '?')}")
            print(f"\nTest matching with:")
            print(f"  POST {API_BASE}/api/kb/match/{{rfp_id}}")
        except Exception:
            pass


if __name__ == "__main__":
    ingest_all()