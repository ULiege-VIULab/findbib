"""Conference dates and locations for OpenReview citations.

A virtual edition gets the city that was planned (ICML 2020: Vienna; ICLR 2020:
Addis Ababa), else ``city-virtual`` ("Virtual"), as in the findbib library.
"""
from typing import Dict

ICML_METADATA_BY_YEAR: Dict[int, Dict[str, str]] = {
    # Historical conference locations follow the official ICML archive and
    # conference pages; PMLR's own BibTeX supplies each paper's month.
    1980: {"address": "city-pittsburgh"},
    1983: {"address": "Monticello, Illinois, USA"},
    1985: {"address": "Skytop, Pennsylvania, USA"},
    1987: {"address": "Irvine, California, USA"},
    1988: {"address": "Ann Arbor, Michigan, USA"},
    1989: {"address": "Ithaca, New York, USA"},
    1990: {"address": "city-austin"},
    1991: {"address": "Evanston, Illinois, USA"},
    1992: {"address": "Aberdeen, Scotland, United Kingdom"},
    1993: {"address": "Amherst, Massachusetts, USA"},
    1994: {"address": "New Brunswick, New Jersey, USA"},
    1995: {"address": "city-laketahoe"},
    1996: {"address": "Bari, Italy"},
    1997: {"address": "city-nashville"},
    1998: {"address": "city-madison"},
    1999: {"address": "Bled, Slovenia"},
    2000: {"address": "city-stanford"},
    2001: {"address": "Williamstown, Massachusetts, USA"},
    2002: {"address": "city-sydney"},
    2003: {"address": "city-washington"},
    2004: {"address": "Banff, Alberta, Canada"},
    2005: {"address": "Bonn, Germany"},
    2006: {"address": "city-pittsburgh"},
    2007: {"address": "city-corvallis"},
    2008: {"address": "Helsinki, Finland"},
    2009: {"address": "city-montreal"},
    2010: {"address": "Haifa, Israel"},
    2011: {"address": "Bellevue, Washington, USA"},
    2012: {"address": "city-edinburgh"},
    2013: {"month": "jun", "address": "city-atlanta"},
    2014: {"month": "jun", "address": "city-beijing"},
    2015: {"month": "jul", "address": "city-lille"},
    2016: {"month": "jun", "address": "city-newyork"},
    2017: {"month": "aug", "address": "city-sydney"},
    2018: {"month": "jul", "address": "city-stockholm"},
    2019: {"month": "jun", "address": "city-longbeach"},
    2020: {"month": "jul", "address": "city-vienna"},  # virtual (planned in Vienna)
    2021: {"month": "jul", "address": "city-virtual"},
    2022: {"month": "jul", "address": "city-baltimore"},
    2023: {"month": "jul", "address": "city-honolulu"},
    2024: {"month": "jul", "address": "city-vienna"},
    2025: {"month": "jul", "address": "city-vancouver"},
    2026: {"month": "jul", "address": "city-seoul"},
}


ICLR_METADATA_BY_YEAR: Dict[int, Dict[str, str]] = {
    2013: {"month": "may", "address": "Scottsdale, Arizona, USA"},  # https://iclr.cc/archive/2013/
    2014: {"month": "apr", "address": "Banff, Alberta, Canada"},  # https://iclr.cc/archive/2014/old-site/
    2015: {"month": "may", "address": "city-sandiego"},  # https://iclr.cc/archive/www/2015.html
    2016: {"month": "may", "address": "city-sanjuan"},  # https://iclr.cc/archive/www/2016.html
    2017: {"month": "apr", "address": "city-toulon"},  # https://iclr.cc/archive/www/doku.php?id=iclr2017:main.html
    2018: {"month": "apr", "address": "city-vancouver"},  # https://iclr.cc/Conferences/2018
    2019: {"month": "may", "address": "city-neworleans"},  # https://iclr.cc/Conferences/2019
    2020: {"month": "apr", "address": "city-addisababa"},  # virtual (planned in Addis Ababa) https://iclr.cc/Conferences/2020/virtual
    2021: {"month": "may", "address": "city-virtual"},  # https://iclr.cc/Conferences/2021/CallForPapers
    2022: {"month": "apr", "address": "city-virtual"},  # https://iclr.cc/Conferences/2022/Dates
    2023: {"month": "may", "address": "city-kigali"},  # https://iclr.cc/Conferences/2023
    2024: {"month": "may", "address": "city-vienna"},  # https://iclr.cc/Conferences/2024
    2025: {"month": "apr", "address": "city-singapore"},  # https://iclr.cc/Conferences/2025
    2026: {"month": "apr", "address": "city-rio"},  # https://iclr.cc/Conferences/2026
}
