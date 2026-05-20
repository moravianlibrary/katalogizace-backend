from app.workflows.workflow_services import LLMAdapter
from typing import cast
from openai.types.chat import ChatCompletionMessageParam
from pydantic import BaseModel
import logging 
logger = logging.getLogger(__name__)

COUNTRY_CODES: list[dict[str, str]] = [
  {
    "country": "Afghanistan",
    "marc_code": "af"
  },
  {
    "country": "Albania",
    "marc_code": "aa"
  },
  {
    "country": "Algeria",
    "marc_code": "ae"
  },
  {
    "country": "Angola",
    "marc_code": "ao"
  },
  {
    "country": "Argentina",
    "marc_code": "ag"
  },
  {
    "country": "Armenia",
    "marc_code": "ai"
  },
  {
    "country": "Australia",
    "marc_code": "at"
  },
  {
    "country": "Austria",
    "marc_code": "au"
  },
  {
    "country": "Azerbaijan",
    "marc_code": "aj"
  },
  {
    "country": "Bahamas",
    "marc_code": "bf"
  },
  {
    "country": "Bahrain",
    "marc_code": "ba"
  },
  {
    "country": "Bangladesh",
    "marc_code": "bg"
  },
  {
    "country": "Belarus",
    "marc_code": "bw"
  },
  {
    "country": "Belgium",
    "marc_code": "be"
  },
  {
    "country": "Belize",
    "marc_code": "bh"
  },
  {
    "country": "Benin",
    "marc_code": "dm"
  },
  {
    "country": "Bhutan",
    "marc_code": "bt"
  },
  {
    "country": "Bolivia",
    "marc_code": "bo"
  },
  {
    "country": "Bosnia and Herzegovina",
    "marc_code": "bn"
  },
  {
    "country": "Botswana",
    "marc_code": "bs"
  },
  {
    "country": "Brazil",
    "marc_code": "bl"
  },
  {
    "country": "Brunei",
    "marc_code": "bx"
  },
  {
    "country": "Bulgaria",
    "marc_code": "bu"
  },
  {
    "country": "Burkina Faso",
    "marc_code": "uv"
  },
  {
    "country": "Burundi",
    "marc_code": "bd"
  },
  {
    "country": "Cambodia",
    "marc_code": "cb"
  },
  {
    "country": "Cameroon",
    "marc_code": "cm"
  },
  {
    "country": "Canada",
    "marc_code": "xxc"
  },
  {
    "country": "Cape Verde",
    "marc_code": "cv"
  },
  {
    "country": "Central African Republic",
    "marc_code": "cx"
  },
  {
    "country": "Chad",
    "marc_code": "cd"
  },
  {
    "country": "Chile",
    "marc_code": "cl"
  },
  {
    "country": "China",
    "marc_code": "cc"
  },
  {
    "country": "Colombia",
    "marc_code": "ck"
  },
  {
    "country": "Congo (Democratic Republic)",
    "marc_code": "cg"
  },
  {
    "country": "Congo (Republic)",
    "marc_code": "cf"
  },
  {
    "country": "Costa Rica",
    "marc_code": "cr"
  },
  {
    "country": "Croatia",
    "marc_code": "ci"
  },
  {
    "country": "Cuba",
    "marc_code": "cu"
  },
  {
    "country": "Cyprus",
    "marc_code": "cy"
  },
  {
    "country": "Czech Republic",
    "marc_code": "xr"
  },
  {
    "country": "Denmark",
    "marc_code": "dk"
  },
  {
    "country": "Dominican Republic",
    "marc_code": "dr"
  },
  {
    "country": "Ecuador",
    "marc_code": "ec"
  },
  {
    "country": "Egypt",
    "marc_code": "ua"
  },
  {
    "country": "El Salvador",
    "marc_code": "es"
  },
  {
    "country": "Eritrea",
    "marc_code": "ea"
  },
  {
    "country": "Estonia",
    "marc_code": "er"
  },
  {
    "country": "Ethiopia",
    "marc_code": "et"
  },
  {
    "country": "Fiji",
    "marc_code": "fj"
  },
  {
    "country": "Finland",
    "marc_code": "fi"
  },
  {
    "country": "France",
    "marc_code": "fr"
  },
  {
    "country": "Gabon",
    "marc_code": "go"
  },
  {
    "country": "Gambia",
    "marc_code": "gm"
  },
  {
    "country": "Georgia",
    "marc_code": "gs"
  },
  {
    "country": "Germany",
    "marc_code": "gw"
  },
  {
    "country": "Ghana",
    "marc_code": "gh"
  },
  {
    "country": "Greece",
    "marc_code": "gr"
  },
  {
    "country": "Guatemala",
    "marc_code": "gt"
  },
  {
    "country": "Guinea",
    "marc_code": "gv"
  },
  {
    "country": "Guinea-Bissau",
    "marc_code": "pg"
  },
  {
    "country": "Guyana",
    "marc_code": "gy"
  },
  {
    "country": "Haiti",
    "marc_code": "ht"
  },
  {
    "country": "Honduras",
    "marc_code": "ho"
  },
  {
    "country": "Hungary",
    "marc_code": "hu"
  },
  {
    "country": "Iceland",
    "marc_code": "ic"
  },
  {
    "country": "India",
    "marc_code": "ii"
  },
  {
    "country": "Indonesia",
    "marc_code": "io"
  },
  {
    "country": "Iran",
    "marc_code": "ir"
  },
  {
    "country": "Iraq",
    "marc_code": "iq"
  },
  {
    "country": "Ireland",
    "marc_code": "ie"
  },
  {
    "country": "Israel",
    "marc_code": "is"
  },
  {
    "country": "Italy",
    "marc_code": "it"
  },
  {
    "country": "Jamaica",
    "marc_code": "jm"
  },
  {
    "country": "Japan",
    "marc_code": "ja"
  },
  {
    "country": "Jordan",
    "marc_code": "jo"
  },
  {
    "country": "Kazakhstan",
    "marc_code": "kz"
  },
  {
    "country": "Kenya",
    "marc_code": "ke"
  },
  {
    "country": "Korea, North",
    "marc_code": "kn"
  },
  {
    "country": "Korea, South",
    "marc_code": "ko"
  },
  {
    "country": "Kosovo",
    "marc_code": "kv"
  },
  {
    "country": "Kuwait",
    "marc_code": "ku"
  },
  {
    "country": "Kyrgyzstan",
    "marc_code": "kg"
  },
  {
    "country": "Laos",
    "marc_code": "ls"
  },
  {
    "country": "Lebanon",
    "marc_code": "le"
  },
  {
    "country": "Liberia",
    "marc_code": "lb"
  },
  {
    "country": "Libya",
    "marc_code": "ly"
  },
  {
    "country": "Lithuania",
    "marc_code": "li"
  },
  {
    "country": "Luxembourg",
    "marc_code": "lu"
  },
  {
    "country": "Madagascar",
    "marc_code": "mg"
  },
  {
    "country": "Malawi",
    "marc_code": "mw"
  },
  {
    "country": "Malaysia",
    "marc_code": "my"
  },
  {
    "country": "Mali",
    "marc_code": "ml"
  },
  {
    "country": "Mauritania",
    "marc_code": "mu"
  },
  {
    "country": "Mauritius",
    "marc_code": "mf"
  },
  {
    "country": "Mexico",
    "marc_code": "mx"
  },
  {
    "country": "Moldova",
    "marc_code": "mv"
  },
  {
    "country": "Mongolia",
    "marc_code": "mp"
  },
  {
    "country": "Montenegro",
    "marc_code": "mo"
  },
  {
    "country": "Morocco",
    "marc_code": "mr"
  },
  {
    "country": "Mozambique",
    "marc_code": "mz"
  },
  {
    "country": "Myanmar",
    "marc_code": "br"
  },
  {
    "country": "Namibia",
    "marc_code": "sx"
  },
  {
    "country": "Nepal",
    "marc_code": "np"
  },
  {
    "country": "Netherlands",
    "marc_code": "ne"
  },
  {
    "country": "New Zealand",
    "marc_code": "nz"
  },
  {
    "country": "Nicaragua",
    "marc_code": "nq"
  },
  {
    "country": "Niger",
    "marc_code": "ng"
  },
  {
    "country": "Nigeria",
    "marc_code": "nr"
  },
  {
    "country": "North Macedonia",
    "marc_code": "xn"
  },
  {
    "country": "Norway",
    "marc_code": "no"
  },
  {
    "country": "Oman",
    "marc_code": "mk"
  },
  {
    "country": "Pakistan",
    "marc_code": "pk"
  },
  {
    "country": "Panama",
    "marc_code": "pn"
  },
  {
    "country": "Papua New Guinea",
    "marc_code": "pp"
  },
  {
    "country": "Paraguay",
    "marc_code": "py"
  },
  {
    "country": "Peru",
    "marc_code": "pe"
  },
  {
    "country": "Philippines",
    "marc_code": "ph"
  },
  {
    "country": "Poland",
    "marc_code": "pl"
  },
  {
    "country": "Portugal",
    "marc_code": "po"
  },
  {
    "country": "Qatar",
    "marc_code": "qa"
  },
  {
    "country": "Romania",
    "marc_code": "rm"
  },
  {
    "country": "Russia",
    "marc_code": "ru"
  },
  {
    "country": "Rwanda",
    "marc_code": "rw"
  },
  {
    "country": "Saudi Arabia",
    "marc_code": "su"
  },
  {
    "country": "Senegal",
    "marc_code": "sg"
  },
  {
    "country": "Sierra Leone",
    "marc_code": "sl"
  },
  {
    "country": "Slovakia",
    "marc_code": "xo"
  },
  {
    "country": "Slovenia",
    "marc_code": "xv"
  },
  {
    "country": "Solomon Islands",
    "marc_code": "bp"
  },
  {
    "country": "Somalia",
    "marc_code": "so"
  },
  {
    "country": "South Africa",
    "marc_code": "sa"
  },
  {
    "country": "Spain",
    "marc_code": "sp"
  },
  {
    "country": "Sri Lanka",
    "marc_code": "ce"
  },
  {
    "country": "Sudan",
    "marc_code": "sj"
  },
  {
    "country": "Suriname",
    "marc_code": "sr"
  },
  {
    "country": "Sweden",
    "marc_code": "sw"
  },
  {
    "country": "Switzerland",
    "marc_code": "sz"
  },
  {
    "country": "Syria",
    "marc_code": "sy"
  },
  {
    "country": "Tajikistan",
    "marc_code": "ta"
  },
  {
    "country": "Tanzania",
    "marc_code": "tz"
  },
  {
    "country": "Thailand",
    "marc_code": "th"
  },
  {
    "country": "Timor-Leste",
    "marc_code": "em"
  },
  {
    "country": "Togo",
    "marc_code": "tg"
  },
  {
    "country": "Trinidad and Tobago",
    "marc_code": "tr"
  },
  {
    "country": "Tunisia",
    "marc_code": "ti"
  },
  {
    "country": "Turkey",
    "marc_code": "tu"
  },
  {
    "country": "Turkmenistan",
    "marc_code": "tk"
  },
  {
    "country": "Uganda",
    "marc_code": "ug"
  },
  {
    "country": "Ukraine",
    "marc_code": "un"
  },
  {
    "country": "United Arab Emirates",
    "marc_code": "ts"
  },
  {
    "country": "United Kingdom",
    "marc_code": "xxk"
  },
  {
    "country": "United States",
    "marc_code": "xxu"
  },
  {
    "country": "Uruguay",
    "marc_code": "uy"
  },
  {
    "country": "Uzbekistan",
    "marc_code": "uz"
  },
  {
    "country": "Venezuela",
    "marc_code": "ve"
  },
  {
    "country": "Vietnam",
    "marc_code": "vm"
  },
  {
    "country": "Yemen",
    "marc_code": "ye"
  },
  {
    "country": "Zambia",
    "marc_code": "za"
  },
  {
    "country": "Zimbabwe",
    "marc_code": "rh"
  }
]

class CountryCodeAssignment(BaseModel):
    place: str
    marc_code: str

class CountryCodePlacesAssignment(BaseModel):
    places_assignment: list[CountryCodeAssignment]

def assign_country_codes(places: list[str] | None, llm_client: LLMAdapter, model: str) -> CountryCodePlacesAssignment | None:
    if places is None:
        return None
    messages: list[ChatCompletionMessageParam] = [
        {
            "role": "user",
            "content": f"""
            Assign correct MARC21 country codes to the names of the cities / places where the work (book) was published.

            For each place, assign a single most fitting country code. Assign the codes in the same order as the places are listed in the input.

            Country codes table:
            {COUNTRY_CODES}


            INPUT places:
            {places}
            """,
        },

    ]
    try:
        result_obj = llm_client.chat_completion_structured_output(
            model=model,
            messages=messages,
            response_format=CountryCodePlacesAssignment,
            temperature=0.1,
        )
        result_obj = cast(CountryCodePlacesAssignment, result_obj)
        return result_obj
    except Exception as e:
        logger.error(f"LLM normalization failed for {places}: {e}")
        return None


