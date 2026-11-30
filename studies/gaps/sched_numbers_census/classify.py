"""Family classifier for the census (title regexes, first match wins). Frozen together with protocol.md."""
import re

# (family, group, regex on lower-case event title)
# group: MACRO = covered by econ_release_sniper; FIX = continuous price fixings/touches covered by finance and
# crypto_levels studies; CONT = continuous counters / rankings with no publication second; NEW = tape-sample candidates.
FAMILIES = [
    ("macro_us_bls_bea", "MACRO", r"inflation us|core cpi|^cpi|\bppi\b|core pce|\bpce\b|jobs added|unemployment rate|jolts|payroll|gdp growth|^gdp|\bism\b|consumer sentiment"),
    ("central_banks", "MACRO", r"fed decision|decision in|interest rates:|rate decision|dissent at the|fed decisions"),
    ("macro_non_us", "MACRO", r"inflation (china|uk|japan|canada|euro|germany|brazil|argentina|mexico|india|turkey)|monthly inflation|annual inflation|unemployment rate canada|canada gdp|gdp (q|growth)"),
    ("eggs_cpi_avg_price", "NEW", r"dozen eggs"),
    ("earnings_beat", "NEW", r"beat quarterly earnings|beat earnings"),
    ("company_operating", "NEW", r"deliver(ies|y)|subscribers|revenue|first week album sales|album sales"),
    ("netflix_top10", "NEW", r"netflix (show|movie)|netflix show|netflix movie"),
    ("billboard", "NEW", r"billboard hot"),
    ("spotify_weekly", "NEW", r"spotify song|spotify artist this week|spotify album this week"),
    ("box_office", "NEW", r"box office|domestic gross"),
    ("app_store_rank", "CONT", r"app store"),
    ("crypto_etf_flows", "NEW", r"etf flows"),
    ("aaa_gas", "NEW", r"gas prices on|gas hit|will gas be"),
    ("eia_crude", "NEW", r"crude oil reserves|crude inventor|oil inventor"),
    ("mortgage_pmms", "NEW", r"mortgage rate"),
    ("cdc_measles", "NEW", r"measles"),
    ("ship_transits", "NEW", r"ships transit|ship transits|ships transiting|container ship"),
    ("gpu_rental_index", "NEW", r"gpu rental"),
    ("openrouter", "CONT", r"openrouter"),
    ("youtube_views", "CONT", r"of views of|views of"),
    ("metadao_sales", "NEW", r"metadao"),
    ("home_value_index", "NEW", r"median home value"),
    ("earthquakes", "CONT", r"earthquake"),
    ("ai_rankings", "CONT", r"ai model|ai lab|ai company|ai agent|arena"),
    ("price_updown", "FIX", r"up or down"),
    ("price_close_above", "FIX", r"closes above|close above|finish week|closes week|above ___ on|price on |\bopens\b"),
    ("price_touch", "FIX", r"\bhit\b|how high will|how low will|all time high|largest company|net worth|richest"),
]
_C = [(f, g, re.compile(r)) for f, g, r in FAMILIES]


def classify(title: str):
    t = (title or "").lower()
    for f, g, rx in _C:
        if rx.search(t):
            return f, g
    return None, None
