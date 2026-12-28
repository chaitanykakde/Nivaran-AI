"""Proposed source registry. Official feeds stay disabled until verified."""
OFFICIAL_SOURCES = {
    "nanded": ("Nanded Collectorate", "https://nanded.gov.in/en/notice_category/announcements/", "D006 D012 D019 D020"),
    "nwcmc": ("Nanded Waghala City Municipal Corporation", "https://nwcmc.gov.in/", "D002 D003 D008"),
    "nwcmc-circulars": ("NWCMC Orders and Circulars", "https://www.nwcmc.gov.in/web/filterwiespdf-view.php?uid=0&id=ENG&cmd=clear", "D002 D003 D008 D010"),
    "zpnanded": ("Nanded Zilla Parishad", "https://zpnanded.maharashtra.gov.in/", "D007 D011"),
    "nanded-police": ("Nanded Police", "https://nandedpolice.gov.in/", "D016"),
    "pwd": ("Maharashtra Public Works", "https://pwd.maharashtra.gov.in/", "D001"),
    "water": ("Maharashtra Water", "https://water.maharashtra.gov.in/", "D002 D003"),
    "health": ("Maharashtra Public Health", "https://phd.maharashtra.gov.in/", "D004"),
    "electricity": ("Mahadiscom", "https://mahadiscom.in/", "D005"),
    "aaple-sarkar": ("Aaple Sarkar", "https://aaplesarkar.maharashtra.gov.in/", "D006 D020"),
    "women-child": ("Maharashtra Women and Child Development", "https://womenchild.maharashtra.gov.in/", "D009 D017 D018"),
    "social-justice": ("Maharashtra Social Justice", "https://sjsa.maharashtra.gov.in/", "D010"),
    "education": ("Maharashtra Education", "https://education.maharashtra.gov.in/", "D011"),
    "transport": ("Maharashtra Transport", "https://transport.maharashtra.gov.in/", "D012"),
    "agriculture": ("Maharashtra Agriculture", "https://krishi.maharashtra.gov.in/", "D013"),
    "animal-husbandry": ("Maharashtra Animal Husbandry", "https://dahd.maharashtra.gov.in/", "D014"),
    "civil-supplies": ("Maharashtra Food and Civil Supplies", "https://mahafood.gov.in/", "D015"),
}


def seed_sources(db):
    from urllib.parse import urlsplit

    for key, (issuer, url, departments) in OFFICIAL_SOURCES.items():
        host = urlsplit(url).hostname
        hosts = {
            "nanded": ["nanded.gov.in", "cdn.s3waas.gov.in"],
            "nwcmc": ["nwcmc.gov.in", "www.nwcmc.gov.in"],
            "nwcmc-circulars": ["nwcmc.gov.in", "www.nwcmc.gov.in"],
        }.get(key, [host])
        db.execute(
            """INSERT INTO department_notice_sources
               (source_id,issuer,index_url,allowed_hosts,department_ids,taluka_ids,source_kind)
               VALUES (%s,%s,%s,%s,%s,%s,'OFFICIAL') ON CONFLICT DO NOTHING""",
            (key, issuer, url, hosts, departments.split(), ["T015"] if key.startswith("nwcmc") else []),
        )
    db.execute("""INSERT INTO department_notice_sources
                  (source_id,issuer,department_ids,enabled,source_kind)
                  VALUES ('officer-upload','Officer circular',ARRAY[]::text[],true,'UPLOAD')
                  ON CONFLICT DO NOTHING""")
