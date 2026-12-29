"""The files and answers that the table is made from. Each one is loaded once and kept in build/raw/<name>/."""

import json
import pathlib

import requests

try:
    import truststore  # uses the certificates of the computer, needed behind some company networks
    truststore.inject_into_ssl()
except ImportError:
    pass

ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW = ROOT / "build" / "raw"
WEB = requests.Session()
WEB.headers["User-Agent"] = "Mozilla/5.0 (compatible; research-script/1.0)"

FILES = {
    # France
    "fr_services": "https://www.services.eaufrance.fr/documents/openData/SISPEA_FR_2024_AEP.zip",
    "fr_services25": "https://www.services.eaufrance.fr/documents/openData/SISPEA_FR_2025_AEP.zip",
    "fr_services22": "https://www.services.eaufrance.fr/documents/openData/SISPEA_FR_2022_AEP.zip",  # these three only for years.py
    "fr_services19": "https://www.services.eaufrance.fr/documents/openData/SISPEA_FR_2019_AEP.zip",
    "fr_services16": "https://www.services.eaufrance.fr/documents/openData/SISPEA_FR_2016_AEP.zip",
    "fr_members": "https://www.services.eaufrance.fr/documents/serviceMembers/CompositionCommunaleServices_AEP_2024.zip",
    "fr_people": "https://www.insee.fr/fr/statistiques/fichier/3698339/base-pop-historiques-1876-2025.xlsx",
    "fr_people22": "https://www.insee.fr/fr/statistiques/fichier/8290591/ensemble.zip",
    # Italy
    "it_people": "https://demo.istat.it/data/posas/POSAS_2026_it_Comuni.zip",
    "it_people19": "https://demo.istat.it/data/posas/POSAS_2019_it_Comuni.zip",
    "it_borders": "https://www.istat.it/storage/cartografia/confini_amministrativi/generalizzati/Limiti01012018_g.zip",
    "it_borders26": "https://www.istat.it/storage/cartografia/confini_amministrativi/generalizzati/2026/Limiti01012026_g.zip",
    # Brazil
    "br_water": "https://www.gov.br/cidades/pt-br/acesso-a-informacao/acoes-e-programas/saneamento/sinisa/resultados-sinisa/2026/SINISA_Planilhas_Agua_2025.zip",
    "br_borders": "https://servicodados.ibge.gov.br/api/v3/malhas/paises/BR?intrarregiao=municipio&formato=application/vnd.geo%2Bjson&qualidade=intermediaria",
    # USA
    "us_water": "https://www.sciencebase.gov/catalog/file/get/5af3311be4b0da30c1b245d8?name=usco2015v2.0.csv",
    "us_people": "https://www2.census.gov/programs-surveys/popest/datasets/2020-2025/counties/totals/co-est2025-alldata.csv",
    "us_people21": "https://www2.census.gov/programs-surveys/popest/datasets/2020-2021/counties/totals/co-est2021-alldata.csv",
    "us_borders": "https://www2.census.gov/geo/tiger/GENZ2018/shp/cb_2018_us_county_500k.zip",
    # Germany
    "de_people": "https://www.destatis.de/DE/Themen/Laender-Regionen/Regionales/Gemeindeverzeichnis/Administrativ/04-kreise.xlsx?__blob=publicationFile",
    "de_borders": "https://daten.gdz.bkg.bund.de/produkte/vg/vg1000_ebenen_1231/aktuell/vg1000_12-31.utm32s.shape.ebenen.zip",
    # Poland, Portugal: copies of the official border files, because the official servers often don't answer
    "pl_borders": "https://gis-support.pl/downloads/2026/gminy.zip",
    "pt_borders": "https://raw.githubusercontent.com/nmota/caop_GeoJSON/master/Portugal_Municipalities.geojson",
    # Norway, Catalonia
    "no_borders": "https://nedlasting.geonorge.no/geonorge/Basisdata/Kommuner/GeoJSON/Basisdata_0000_Norge_25833_Kommuner_GeoJSON.zip",
    "ct_borders": "https://www.geoboundaries.org/data/snapshots/1c423398df24ddf6e730b116567d2181c9782778d0459c3f3b76ca2f9f12b6bc/gbOpen/ESP/ADM3/geoBoundaries-ESP-ADM3_simplified.geojson",
    # The world
    "world": "https://naciscdn.org/naturalearth/10m/cultural/ne_10m_admin_0_countries.zip",
    "regions": "https://naciscdn.org/naturalearth/10m/cultural/ne_10m_admin_1_states_provinces.zip",
    "ca_water": "https://www150.statcan.gc.ca/n1/tbl/csv/38100271-eng.zip",
    "my_people": "https://storage.dosm.gov.my/population/population_state.csv",
    "un_homes": "https://unstats.un.org/unsd/envstats/Questionnaires/2024/Tables/Net freshwater supplied by water supply industry to households.xlsx",
    "un_all": "https://unstats.un.org/unsd/envstats/Questionnaires/2024/Tables/Net freshwater supplied by water supply industry.xlsx",
    "un_people": "https://unstats.un.org/unsd/envstats/Questionnaires/2024/Tables/Total population supplied by water supply industry.xlsx",
    # Only for the pictures of the guide
    "lakes": "https://naciscdn.org/naturalearth/10m/physical/ne_10m_lakes.zip",
    "font_title": "https://raw.githubusercontent.com/adobe-fonts/source-serif/release/TTF/SourceSerif4Display-SemiboldIt.ttf",
    "font_text": "https://raw.githubusercontent.com/google/fonts/main/ofl/poppins/Poppins-Regular.ttf",
    "font_bold": "https://raw.githubusercontent.com/google/fonts/main/ofl/poppins/Poppins-SemiBold.ttf",
}


def file(name: str) -> pathlib.Path:
    """The path of a source file. It is loaded the first time."""
    url = FILES[name]
    ending = {"us_water": ".csv", "br_borders": ".json"}.get(name) or "".join(pathlib.Path(url.split("?")[0]).suffixes[-1:])
    path = RAW / name / f"file{ending}"  # short names: Windows stops at 260 characters
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with WEB.get(url, timeout=(20, 120), stream=True) as answer:
            answer.raise_for_status()
            part = path.with_name(path.name + ".part")
            with open(part, "wb") as out:
                out.writelines(answer.iter_content(1 << 20))
        part.replace(path)
    return path


def answer(name: str, url: str, params: dict | None = None, send: dict | None = None, headers: dict | None = None):
    """The answer of a web service, kept as JSON (or as text, when it isn't JSON)."""
    path = RAW / name.split("/")[0] / (name.split("/")[-1] + ".json")
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        call = WEB.post(url, json=send, headers=headers, timeout=110) if send is not None else WEB.get(url, params=params, headers=headers, timeout=110)
        call.raise_for_status()
        call.encoding = "utf-8"
        path.write_text(call.text, encoding="utf-8")
    text = path.read_text(encoding="utf-8")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text
