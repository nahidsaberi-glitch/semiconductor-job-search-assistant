# LLM provider config for the AI-assisted cover letter path (Smart Apply's
# "Build AI Package — Gemini" button; see services/llm/). Kept as plain
# constants here, not scattered through the app, so switching providers or
# models later is a one-line change plus a new services/llm/<provider>.py
# file -- never a change to the services that consume an LLMProvider.
#
# gemini-3.6-flash chosen 2026-08: current stable/GA Flash model (not
# preview), supports structured JSON output, free-tier accessible via
# Google AI Studio. Revisit this value as Gemini's model lineup changes --
# check https://ai.google.dev/gemini-api/docs/models for the current
# recommended stable Flash model before assuming this is still it.
LLM_PROVIDER = "gemini"
LLM_MODEL = "gemini-3.6-flash"

TARGET_COMPANIES = [
    "Intel", "AMD", "NVIDIA", "Apple", "Qualcomm", "Broadcom", "Marvell", "Cisco",
    "Micron", "Western Digital", "Seagate",
    "Texas Instruments", "Analog Devices", "Skyworks Solutions", "Qorvo",
    "NXP Semiconductors", "onsemi", "Infineon",
    "GlobalFoundries", "Tower Semiconductor", "TSMC",
    "Applied Materials", "Lam Research", "KLA", "ASML",
    "Advantest", "Teradyne", "Keysight",
    "Cadence", "Synopsys",
    "SiTime", "Bosch",
    "Astera Labs", "Ayar Labs", "Rambus",
    "Altera", "Etched", "Zoox",
    # Added 2026-12 from companies applied to.
    "Solidigm", "Nokia", "Onto Innovation", "OpenAI", "Annapurna Labs",
    "AmberSemi", "Architect Labs", "Omni Design Technologies", "OpenLight",
    "ScaleFlux", "Southchip Semiconductor", "Headway Technologies",
    "Vector Atomic", "Avaya", "Eaton", "Exponent", "Conversion",
]

# A separate, user-curated priority list, distinct from TARGET_COMPANIES.
# Selectable as its own "Green companies" source in the UI so it can be
# searched independently of the default company list -- see app.py's
# `sources` handling. Only company identity is kept here; nothing else from
# the personal list this was built from is relevant to job search and isn't
# stored.
GREEN_COMPANIES = [
    "ROHM Semiconductor", "MediaTek", "SK hynix", "Faraday Technology",
    "Silicon Motion", "Achronix", "Syntiant",
    "femtoAI", "Multibeam",
    "Sumitomo Electric Device Innovations", "Socionext",
    "ASE Technology", "Phison", "Winbond", "Realtek",
    "Airoha Technology", "Parade Technologies",
    "Richtek", "UMC", "Sony Semiconductor Solutions",
    "Kioxia", "Renesas",
]

CAREER_PATHS = {
    "DFT / Test Engineering": [
        "DFT", "scan", "scan logic", "scan compression", "ATPG", "TATPG",
        "MBIST", "LBIST", "JTAG", "IJTAG", "boundary scan", "BIST",
        "test compression", "stuck-at fault", "transition fault",
        "cell-aware test", "fault coverage", "pattern generation",
        "pattern reduction", "wafer sort", "ATE", "Advantest", "Teradyne",
        "test program", "test development", "production test"
    ],
    "Product Engineering": [
        "product engineer", "product development engineer", "yield analysis",
        "yield improvement", "wafer sort", "ATE", "high volume manufacturing",
        "production", "NPI", "test cost reduction", "DPPM", "PRQ",
        "product qualification", "data analysis", "manufacturing support"
    ],
    "Validation Engineering": [
        "validation engineer", "silicon validation", "post-silicon validation",
        "system validation", "bring-up", "characterization", "debug",
        "Python", "automation", "lab validation", "SoC", "CPU", "GPU",
        "PCIe", "DDR", "HBM", "high speed", "board bring-up"
    ],
    "Reliability Engineering": [
        "reliability engineer", "HTOL", "HAST", "uHAST", "THB", "TC",
        "HTSL", "burn-in", "JEDEC", "qualification", "failure analysis",
        "root cause analysis", "infant mortality", "wear-out", "FIT",
        "MTTF", "DPPM", "ESD", "latch-up", "corrosion",
        "moisture sensitivity", "MSL", "package reliability", "reliability testing"
    ],
    "Manufacturing / NPI": [
        "manufacturing engineer", "NPI", "process engineer", "OSAT",
        "assembly", "packaging", "high volume manufacturing",
        "process control", "SPC", "yield ramp", "production ramp",
        "factory", "operations", "supply chain"
    ],
    "Packaging Engineering": [
        "packaging engineer", "package reliability", "assembly",
        "substrate", "wire bond", "flip chip", "BGA", "thermal",
        "moisture", "MSL", "reflow", "package qualification",
        "advanced packaging", "2.5D", "3D packaging"
    ],
    "Applications Engineering": [
        "applications engineer", "field applications engineer", "FAE",
        "customer support", "technical support", "pre-sales",
        "post-sales", "debug", "customer issue", "silicon debug",
        "customer engineering"
    ],
    "Process Engineering": [
        "process engineer", "process integration", "process development",
        "lithography", "etch", "deposition", "CMP", "thin films",
        "metrology", "fab", "semiconductor process"
    ],
    "Failure Analysis": [
        "failure analysis", "FA", "root cause", "debug", "RMA",
        "SEM", "TEM", "FIB", "curve trace", "electrical failure analysis",
        "physical failure analysis", "8D", "corrective action"
    ],
    "Yield Engineering": [
        "yield engineer", "yield analysis", "yield improvement",
        "wafer sort", "data analysis", "JMP", "SQL", "Python",
        "SPC", "Pareto", "defect density", "binning", "sort data"
    ],
}

CAREER_PATH_ROLE_QUERIES = {
    "DFT / Test Engineering": ["DFT engineer", "test engineer", "ATPG engineer", "scan engineer", "wafer sort engineer", "ATE engineer", "test development engineer"],
    "Product Engineering": ["product engineer", "product development engineer", "yield engineer"],
    "Validation Engineering": ["validation engineer", "post silicon validation engineer", "silicon validation engineer", "system validation engineer"],
    "Reliability Engineering": ["reliability engineer", "qualification engineer", "failure analysis engineer"],
    "Manufacturing / NPI": ["manufacturing engineer", "NPI engineer", "process engineer"],
    "Packaging Engineering": ["packaging engineer", "package reliability engineer"],
    "Applications Engineering": ["applications engineer", "field applications engineer", "FAE"],
    "Process Engineering": ["process engineer", "process integration engineer", "process development engineer"],
    "Failure Analysis": ["failure analysis engineer", "product failure analysis engineer"],
    "Yield Engineering": ["yield engineer", "yield analysis engineer", "product yield engineer"],
}

CAREER_SITE_URLS = {
    "Solidigm": "https://www.solidigm.com/careers.html",
    "Nokia": "https://www.nokia.com/careers/",
    "Onto Innovation": "https://ontoinnovation.com/careers/",
    "OpenAI": "https://openai.com/careers/",
    "Annapurna Labs": "https://www.amazon.jobs/en/teams/annapurna-labs",
    "AmberSemi": "https://www.ambersemi.com/",
    "Architect Labs": "https://jobs.ashbyhq.com/architect",
    "Omni Design Technologies": "https://jobs.lever.co/omnidesigntech",
    "OpenLight": "https://openlightphotonics.com/careers",
    "ScaleFlux": "https://scaleflux.com/careers/",
    "Southchip Semiconductor": "https://www.southchip.com/",
    "Headway Technologies": "https://www.headway.com/",
    "Vector Atomic": "https://www.vectoratomic.com/",
    "Avaya": "https://www.avaya.com/en/about-avaya/careers/",
    "Eaton": "https://www.eaton.com/us/en-us/company/careers.html",
    "Exponent": "https://careers-exponent.icims.com/",
    "Conversion": "https://jobs.ashbyhq.com/conversion",
    "Intel": "https://jobs.intel.com/",
    "AMD": "https://careers.amd.com/",
    "NVIDIA": "https://www.nvidia.com/en-us/about-nvidia/careers/",
    "Apple": "https://jobs.apple.com/",
    "Qualcomm": "https://careers.qualcomm.com/",
    "Broadcom": "https://careers.broadcom.com/",
    "Marvell": "https://www.marvell.com/company/careers.html",
    "Cisco": "https://jobs.cisco.com/",
    "Micron": "https://www.micron.com/about/careers",
    "Western Digital": "https://jobs.westerndigital.com/",
    "Seagate": "https://careers.seagate.com/",
    "Texas Instruments": "https://careers.ti.com/",
    "Analog Devices": "https://careers.analog.com/",
    "Skyworks Solutions": "https://careers.skyworksinc.com/",
    "Qorvo": "https://careers.qorvo.com/",
    "NXP Semiconductors": "https://www.nxp.com/company/about-nxp/careers",
    "onsemi": "https://www.onsemi.com/company/careers",
    "Infineon": "https://www.infineon.com/careers",
    "GlobalFoundries": "https://gf.com/careers/",
    "Tower Semiconductor": "https://towersemi.com/careers/",
    "TSMC": "https://careers.tsmc.com/",
    "Applied Materials": "https://careers.appliedmaterials.com/",
    "Lam Research": "https://careers.lamresearch.com/",
    "KLA": "https://careers.kla.com/",
    "ASML": "https://www.asml.com/en/careers",
    "Advantest": "https://www.advantest.com/careers/",
    "Teradyne": "https://www.teradyne.com/careers/",
    "Keysight": "https://jobs.keysight.com/",
    "Cadence": "https://www.cadence.com/en_US/home/company/careers.html",
    "Synopsys": "https://careers.synopsys.com/",
    "SiTime": "https://www.sitime.com/company/careers",
    "Bosch": "https://www.bosch.com/careers/",
    "Astera Labs": "https://www.asteralabs.com/careers/",
    "Ayar Labs": "https://www.ayar.com/careers/",
    "Rambus": "https://www.rambus.com/careers/",
    "Altera": "https://altera.com/careers",
    "Etched": "https://job-boards.greenhouse.io/etchedai",
    "Zoox": "https://jobs.lever.co/zoox",
}

# Adzuna's own industry taxonomy (returned per-posting as job.category.label).
# Postings in these categories get a small ranking penalty rather than being
# hidden outright -- a literal keyword hit from the wrong industry (a
# hospital's "CT Scanning" role matching "scan", a grocery clerk's "(Scan)"
# duty) stays visible but sorts below genuinely relevant postings, without
# hardcoding any specific company name. Adjust this list, not the scoring
# code, if this app is ever repointed at a different job vertical.
ADZUNA_LOW_RELEVANCE_CATEGORIES = {
    "healthcare & nursing jobs", "retail jobs", "hospitality & catering jobs",
    "travel jobs", "charity & voluntary jobs", "teaching jobs",
    "social work jobs", "domestic help & cleaning jobs",
    "beauty & wellbeing jobs", "property jobs", "legal jobs",
    "creative & design jobs", "pr, advertising & marketing jobs",
    "sales jobs", "consultancy jobs", "graduate jobs",
}

BAY_AREA_TERMS = [
    "san jose", "santa clara", "sunnyvale", "mountain view", "cupertino",
    "palo alto", "milpitas", "fremont", "san francisco", "san mateo",
    "redwood city", "menlo park", "newark", "hayward", "pleasanton",
    "bay area", "silicon valley", "san bruno", "south san francisco"
]

# Version 4.2 native/direct company career connector configuration.
# Workday/SiTime connectors retrieve jobs directly when a stable public feed is available.
# direct_career_site connectors open the company's official careers/search page directly.
NATIVE_CAREER_CONNECTORS = {
    # --- Added 2026-12 ---
    "OpenAI": {"type": "ashby", "board": "openai", "site_url": "https://jobs.ashbyhq.com/openai"},
    "Architect Labs": {"type": "ashby", "board": "architect", "site_url": "https://jobs.ashbyhq.com/architect"},
    "Conversion": {"type": "ashby", "board": "conversion", "site_url": "https://jobs.ashbyhq.com/conversion"},
    "Omni Design Technologies": {"type": "lever", "account": "omnidesigntech", "site_url": "https://jobs.lever.co/omnidesigntech"},
    "Annapurna Labs": {
        "type": "amazon_jobs",
        "base_query": "Annapurna Labs",
        "business_category": "annapurna",
        "employer_contains": "annapurna",
        "site_url": "https://www.amazon.jobs/en/teams/annapurna-labs",
    },
    "Nokia": {
        # Nokia's careers site runs on Oracle Recruiting Cloud (includes the
        # former Infinera fab in Sunnyvale).
        "type": "oracle_hcm",
        "base_url": "https://fa-evmr-saasfaprod1.fa.ocs.oraclecloud.com",
        "site_number": "CX_1",
        "job_url_template": "https://fa-evmr-saasfaprod1.fa.ocs.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1/job/{id}",
        "site_url": "https://www.nokia.com/careers/",
    },
    # No public job feed found for these; their Bay Area postings come from
    # Adzuna, limited to the company's own employer name.
    "Solidigm": {"type": "adzuna_company", "adzuna_phrase": "Solidigm", "employer_names": ["Solidigm"], "site_url": "https://www.solidigm.com/careers.html"},
    "Onto Innovation": {"type": "adzuna_company", "adzuna_phrase": "Onto Innovation", "employer_names": ["Onto Innovation"], "site_url": "https://ontoinnovation.com/careers/"},
    "OpenLight": {"type": "adzuna_company", "adzuna_phrase": "OpenLight", "employer_names": ["OpenLight"], "site_url": "https://openlightphotonics.com/careers"},
    "Headway Technologies": {"type": "adzuna_company", "adzuna_phrase": "Headway Technologies", "employer_names": ["Headway Technologies"], "site_url": "https://www.headway.com/"},
    "Vector Atomic": {"type": "adzuna_company", "adzuna_phrase": "Vector Atomic", "employer_names": ["Vector Atomic"], "site_url": "https://www.vectoratomic.com/"},
    "Eaton": {"type": "adzuna_company", "adzuna_phrase": "Eaton", "employer_names": ["Eaton Corporation", "Eaton Corp"], "site_url": "https://www.eaton.com/us/en-us/company/careers.html"},
    "Exponent": {"type": "adzuna_company", "adzuna_phrase": "Exponent", "employer_names": ["Exponent Inc", "Exponent, Inc"], "site_url": "https://careers-exponent.icims.com/"},
    "AmberSemi": {"type": "adzuna_company", "adzuna_phrase": "AmberSemi", "employer_names": ["AmberSemi", "Amber Semiconductor"], "site_url": "https://www.ambersemi.com/"},
    "ScaleFlux": {"type": "adzuna_company", "adzuna_phrase": "ScaleFlux", "employer_names": ["ScaleFlux"], "site_url": "https://scaleflux.com/careers/"},
    "Southchip Semiconductor": {"type": "adzuna_company", "adzuna_phrase": "Southchip", "employer_names": ["Southchip"], "site_url": "https://www.southchip.com/"},
    "Avaya": {"type": "adzuna_company", "adzuna_phrase": "Avaya", "employer_names": ["Avaya"], "site_url": "https://www.avaya.com/en/about-avaya/careers/"},
    "Intel": {
        "type": "workday",
        "base_url": "https://intel.wd1.myworkdayjobs.com",
        "tenant": "intel",
        "site": "External",
        "site_url": "https://intel.wd1.myworkdayjobs.com/External",
    },
    "AMD": {
        # careers.amd.com is a Jibe site with a public JSON job feed.
        "type": "jibe",
        "base_url": "https://careers.amd.com",
        "site_url": "https://careers.amd.com/careers-home/jobs",
    },
    "NVIDIA": {
        "type": "workday",
        "base_url": "https://nvidia.wd5.myworkdayjobs.com",
        "tenant": "nvidia",
        "site": "NVIDIAExternalCareerSite",
        "site_url": "https://nvidia.wd5.myworkdayjobs.com/NVIDIAExternalCareerSite",
    },
    "Apple": {"type": "apple", "site_url": "https://jobs.apple.com/"},
    "Qualcomm": {
        "type": "direct_career_site",
        "site_url": "https://careers.qualcomm.com/",
        "search_url_template": "https://careers.qualcomm.com/careers?query={query}",
    },
    "Broadcom": {"type": "workday", "base_url": "https://broadcom.wd1.myworkdayjobs.com", "tenant": "broadcom", "site": "External_Career", "site_url": "https://broadcom.wd1.myworkdayjobs.com/External_Career"},
    "Marvell": {
        "type": "workday",
        "base_url": "https://marvell.wd1.myworkdayjobs.com",
        "tenant": "marvell",
        "site": "MarvellCareers",
        "site_url": "https://marvell.wd1.myworkdayjobs.com/MarvellCareers",
    },
    "Cisco": {
        "type": "workday",
        "base_url": "https://cisco.wd5.myworkdayjobs.com",
        "tenant": "cisco",
        "site": "Cisco_Careers",
        "site_url": "https://cisco.wd5.myworkdayjobs.com/Cisco_Careers",
    },
    "Micron": {
        "type": "workday",
        "base_url": "https://micron.wd1.myworkdayjobs.com",
        "tenant": "micron",
        "site": "External",
        "site_url": "https://micron.wd1.myworkdayjobs.com/External",
    },
    "Western Digital": {
        "type": "direct_career_site",
        "site_url": "https://jobs.westerndigital.com/",
        "search_url_template": "https://jobs.westerndigital.com/search/?q={query}",
    },
    "Seagate": {
        "type": "direct_career_site",
        "site_url": "https://careers.seagate.com/",
        "search_url_template": "https://careers.seagate.com/search/?q={query}",
    },
    "Texas Instruments": {"type": "oracle_hcm", "base_url": "https://edbz.fa.us2.oraclecloud.com", "site_number": "CX", "job_url_template": "https://careers.ti.com/en/sites/CX/job/{id}", "site_url": "https://careers.ti.com/"},
    "Analog Devices": {"type": "workday", "base_url": "https://analogdevices.wd1.myworkdayjobs.com", "tenant": "analogdevices", "site": "External", "site_url": "https://analogdevices.wd1.myworkdayjobs.com/External"},
    "Skyworks Solutions": {
        "type": "direct_career_site",
        "site_url": "https://careers.skyworksinc.com/",
        "search_url_template": "https://careers.skyworksinc.com/search/?q={query}",
    },
    "Qorvo": {
        "type": "direct_career_site",
        "site_url": "https://careers.qorvo.com/",
        "search_url_template": "https://careers.qorvo.com/search/?q={query}",
    },
    "NXP Semiconductors": {
        "type": "direct_career_site",
        "site_url": "https://www.nxp.com/company/about-nxp/careers",
    },
    "onsemi": {"type": "oracle_hcm", "base_url": "https://hctz.fa.us2.oraclecloud.com", "site_number": "CX_1001", "job_url_template": "https://hctz.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1001/job/{id}", "site_url": "https://www.onsemi.com/careers"},
    "Infineon": {
        "type": "direct_career_site",
        "site_url": "https://www.infineon.com/careers",
        "search_url_template": "https://www.infineon.com/cms/en/careers/jobsearch/jobsearch/?query={query}",
    },
    "GlobalFoundries": {
        "type": "workday",
        "base_url": "https://globalfoundries.wd1.myworkdayjobs.com",
        "tenant": "globalfoundries",
        "site": "External",
        "site_url": "https://globalfoundries.wd1.myworkdayjobs.com/External",
    },
    "Tower Semiconductor": {
        "type": "direct_career_site",
        "site_url": "https://towersemi.com/careers/",
    },
    "TSMC": {
        "type": "direct_career_site",
        "site_url": "https://careers.tsmc.com/",
    },
    "Applied Materials": {
        "type": "workday",
        "base_url": "https://amat.wd1.myworkdayjobs.com",
        "tenant": "amat",
        "site": "External",
        "site_url": "https://amat.wd1.myworkdayjobs.com/External",
    },
    "Lam Research": {
        "type": "direct_career_site",
        "site_url": "https://careers.lamresearch.com/",
        "search_url_template": "https://careers.lamresearch.com/search/?q={query}",
    },
    "KLA": {
        "type": "workday",
        "base_url": "https://kla.wd1.myworkdayjobs.com",
        "tenant": "kla",
        "site": "UR",
        "site_url": "https://kla.wd1.myworkdayjobs.com/UR",
    },
    "ASML": {
        "type": "direct_career_site",
        "site_url": "https://www.asml.com/en/careers",
        "search_url_template": "https://www.asml.com/en/careers/find-your-job?query={query}",
    },
    "Advantest": {
        "type": "direct_career_site",
        "site_url": "https://www.advantest.com/careers/",
    },
    "Teradyne": {"type": "successfactors_classic", "host": "jobs.teradyne.com", "site_url": "https://jobs.teradyne.com/"},
    "Keysight": {
        "type": "direct_career_site",
        "site_url": "https://jobs.keysight.com/",
        "search_url_template": "https://jobs.keysight.com/go/Search-Jobs/3982500/?q={query}",
    },
    "Cadence": {
        "type": "workday",
        "base_url": "https://cadence.wd1.myworkdayjobs.com",
        "tenant": "cadence",
        "site": "External_Careers",
        "site_url": "https://cadence.wd1.myworkdayjobs.com/External_Careers",
    },
    "Synopsys": {"type": "radancy", "base_url": "https://careers.synopsys.com", "site_url": "https://careers.synopsys.com/"},
    "SiTime": {
        # sitime.com/job-listings now redirects to this Greenhouse board.
        "type": "greenhouse",
        "board_token": "sitimecorporation",
        "site_url": "https://job-boards.greenhouse.io/sitimecorporation",
    },
    "Bosch": {"type": "smartrecruiters", "company_id": "BoschGroup", "site_url": "https://www.bosch.com/careers/"},
    "Astera Labs": {
        "type": "greenhouse",
        "board_token": "asteralabs",
        "site_url": "https://job-boards.greenhouse.io/asteralabs",
    },
    "Ayar Labs": {
        "type": "direct_career_site",
        "site_url": "https://www.ayar.com/careers/",
    },
    "Rambus": {
        "type": "direct_career_site",
        "site_url": "https://www.rambus.com/careers/",
    },
    "Altera": {
        "type": "workday",
        "base_url": "https://altera.wd1.myworkdayjobs.com",
        "tenant": "altera",
        "site": "Altera",
        "site_url": "https://altera.wd1.myworkdayjobs.com/Altera",
    },
    "Etched": {
        # Etched moved to Ashby; its old Greenhouse board only has a few
        # stale postings.
        "type": "ashby",
        "board": "etched",
        "site_url": "https://jobs.ashbyhq.com/etched",
    },
    "Zoox": {
        "type": "lever",
        "account": "zoox",
        "site_url": "https://jobs.lever.co/zoox",
    },

    # -- Green companies (see GREEN_COMPANIES above) --
    "MediaTek": {
        "type": "direct_career_site",
        "site_url": "https://careers.mediatek.com/en",
    },
    "Silicon Motion": {
        "type": "direct_career_site",
        "site_url": "https://www.siliconmotion.com/company/careers/lists",
    },
    "ROHM Semiconductor": {
        "type": "direct_career_site",
        "site_url": "https://www.rohm.com/job-openings",
    },
    "SK hynix": {"type": "greenhouse", "board_token": "skhynixamerica", "site_url": "https://job-boards.greenhouse.io/skhynixamerica"},
    "Faraday Technology": {
        "type": "direct_career_site",
        "site_url": "https://www.faraday-tech.com/en/main/job",
    },
    "Achronix": {
        "type": "direct_career_site",
        "site_url": "https://www.achronix.com/company/careers",
    },
    "Syntiant": {
        "type": "direct_career_site",
        "site_url": "https://www.syntiant.com/company/careers/",
    },
    "femtoAI": {
        "type": "direct_career_site",
        "site_url": "https://femto.zohorecruit.com/jobs/Careers",
    },
    "Multibeam": {
        "type": "direct_career_site",
        "site_url": "https://multibeamcorp.com/careers/",
    },
    "Sumitomo Electric Device Innovations": {
        "type": "direct_career_site",
        "site_url": "https://sumitomoelectric.com/open-positions/search?c=&r=United%20States&l=&q=",
        "search_url_template": "https://sumitomoelectric.com/open-positions/search?c=&r=United%20States&l=&q={query}",
    },
    "Socionext": {
        "type": "direct_career_site",
        "site_url": "https://socionextus.com/about/career/",
    },
    "ASE Technology": {
        "type": "direct_career_site",
        "site_url": "https://ase.aseglobal.com/careers-us/",
    },
    "Phison": {
        "type": "direct_career_site",
        "site_url": "https://www.phisonenterprise.com/careers/",
    },
    "Winbond": {
        "type": "direct_career_site",
        "site_url": "https://careers.winbond.com/viewalljobs/",
    },
    "Realtek": {
        "type": "direct_career_site",
        "site_url": "https://recruit.realtek.com/Job/Search",
    },
    "Airoha Technology": {
        "type": "direct_career_site",
        "site_url": "https://www.airoha.com/recruit/jobs",
    },
    "Parade Technologies": {
        "type": "direct_career_site",
        "site_url": "https://www.paradetech.com/jobs/",
    },
    "Richtek": {
        "type": "direct_career_site",
        "site_url": "https://richtek.referrals.selectminds.com/?lang=en",
    },
    "UMC": {
        "type": "direct_career_site",
        "site_url": "https://www.umc.com/en/Html/careers",
    },
    "Sony Semiconductor Solutions": {"type": "workday", "base_url": "https://sonyglobal.wd1.myworkdayjobs.com", "tenant": "sonyglobal", "site": "SonyGlobalCareers", "site_url": "https://sonyglobal.wd1.myworkdayjobs.com/SonyGlobalCareers"},
    "Kioxia": {"type": "smartrecruiters", "company_id": "Kioxia", "site_url": "https://americas.kioxia.com/en-us/careers.html"},
    "Renesas": {"type": "smartrecruiters", "company_id": "RenesasElectronics", "site_url": "https://jobs.renesas.com/jobs"},
}
